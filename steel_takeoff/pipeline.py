"""Pipeline orchestrator: wires all modules together and manages data flow.

Outputs: XLSX, CSV, JSON, validation report.
"""

from __future__ import annotations

import csv
import json
import logging
import os
import re
import time
from collections import Counter
from pathlib import Path
from typing import Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from .config import OUTPUT_DIR
from .models import (
    ElementCategory,
    PageType,
    ShapeFamily,
    SteelItem,
    TakeoffResult,
    ValidationIssue,
)
from .modules.ai_helper import AIHelper
from .modules.geometry_extractor import extract_all_pages
from .modules.page_classifier import classify_all_pages
from .modules.profile_detector import detect_profiles
from .modules.quantity_engine import (
    aggregate_summary,
    load_aisc_database,
    process_matched_elements,
    process_schedule_tables,
)
from .modules.scale_calibrator import calibrate_all_pages
from .modules.spatial_matcher import match_all_pages
from .modules.table_extractor import extract_all_tables
from .modules.validation_engine import validate_items, write_validation_report

logger = logging.getLogger(__name__)

# ── Helpers ────────────────────────────────────────────────────────────────────

_STEP_TOTAL = 9


def _banner(msg: str, char: str = "=", width: int = 65) -> None:
    logger.info(char * width)
    logger.info(msg.center(width))
    logger.info(char * width)


def _step_header(step: int, title: str) -> float:
    """Log a step header and return start time."""
    logger.info("")
    logger.info("-" * 65)
    logger.info("  PASO %d/%d : %s", step, _STEP_TOTAL, title)
    logger.info("-" * 65)
    return time.time()


def _step_done(start: float, detail: str = "") -> None:
    elapsed = time.time() - start
    msg = f"  Completado en {elapsed:.1f}s"
    if detail:
        msg += f"  --  {detail}"
    logger.info(msg)


def _detect_floors_from_text(geometries, classifications) -> Optional[int]:
    """Try to detect floor count from text on general notes / all pages."""
    _STORY_PATTERN = re.compile(
        r"(\d+)\s*[-\s]?\s*(?:STOR(?:Y|IES)|LEVEL|FLOOR|PISOS?|NIVELES?)",
        re.IGNORECASE,
    )
    # Search general notes first, then all pages
    target_pages = [c.page_num for c in classifications if c.page_type == PageType.GENERAL_NOTES]
    target_pages += [c.page_num for c in classifications if c.page_num not in target_pages]

    geom_map = {g.page_num: g for g in geometries}
    for pnum in target_pages:
        geom = geom_map.get(pnum)
        if not geom:
            continue
        text = " ".join(w.text for w in geom.words)
        m = _STORY_PATTERN.search(text)
        if m:
            n = int(m.group(1))
            if 1 <= n <= 20:
                return n
    return None


# ═══════════════════════════════════════════════════════════════════════════════
#  MAIN PIPELINE
# ═══════════════════════════════════════════════════════════════════════════════

def run(
    pdf_path: str,
    output_dir: Optional[str] = None,
    debug: bool = False,
    api_key: Optional[str] = None,
    floors: int = 1,
) -> TakeoffResult:
    """Run the full steel takeoff pipeline."""

    pipeline_t0 = time.time()
    out_dir = Path(output_dir) if output_dir else OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    _banner("STEEL TAKEOFF  --  INICIO DEL PIPELINE")
    logger.info("  PDF  : %s", pdf_path)
    logger.info("  OUT  : %s", out_dir.resolve())
    logger.info("  DEBUG: %s", debug)

    # ── AI helper (optional) ────────────────────────────────────────────────
    ai_helper = None
    if api_key or os.getenv("ANTHROPIC_API_KEY"):
        try:
            ai_helper = AIHelper(api_key=api_key, pdf_path=pdf_path)
            logger.info("  AI helper listo (modelo %s)", ai_helper.client.api_key[:8] + "...)")
        except Exception as e:
            logger.warning("  AI helper no disponible: %s", e)
    else:
        logger.info("  AI helper desactivado (sin ANTHROPIC_API_KEY)")

    result = TakeoffResult()

    try:
        # ────────────────────────────────────────────────────────────────────
        #  PASO 1 : Extraer geometria (lineas + texto) de cada pagina
        # ────────────────────────────────────────────────────────────────────
        t0 = _step_header(1, "Extraccion de geometria del PDF")
        geometries = extract_all_pages(pdf_path)

        total_lines = sum(len(g.lines) for g in geometries)
        total_words = sum(len(g.words) for g in geometries)
        logger.info("  Paginas procesadas : %d", len(geometries))
        logger.info("  Lineas extraidas   : %s", f"{total_lines:,}")
        logger.info("  Palabras extraidas : %s", f"{total_words:,}")
        for g in geometries:
            logger.debug(
                "    pg %2d  |  %6d lineas  |  %5d palabras  |  %.0fx%.0f px",
                g.page_num, len(g.lines), len(g.words), g.width, g.height,
            )
        _step_done(t0, f"{len(geometries)} paginas, {total_lines:,} lineas, {total_words:,} palabras")

        if debug:
            _save_json(out_dir / "debug_01_geometries.json", [
                {"page": g.page_num, "lines": len(g.lines),
                 "words": len(g.words), "w": g.width, "h": g.height}
                for g in geometries
            ])

        # ────────────────────────────────────────────────────────────────────
        #  PASO 2 : Clasificar paginas por tipo
        # ────────────────────────────────────────────────────────────────────
        t0 = _step_header(2, "Clasificacion de paginas")
        classifications = classify_all_pages(geometries, ai_helper=ai_helper)
        result.page_classifications = classifications

        type_counts = Counter(c.page_type.value for c in classifications)
        for ptype, cnt in sorted(type_counts.items()):
            logger.info("    %-20s : %d paginas", ptype, cnt)
        for c in classifications:
            logger.debug(
                "    pg %2d  ->  %-20s  (conf=%.2f, sheet=%s)",
                c.page_num, c.page_type.value, c.confidence, c.sheet_id or "-",
            )
        _step_done(t0, f"{len(classifications)} paginas clasificadas")

        if debug:
            _save_json(out_dir / "debug_02_classifications.json", [
                {"page": c.page_num, "type": c.page_type.value,
                 "confidence": round(c.confidence, 3), "sheet_id": c.sheet_id}
                for c in classifications
            ])

        # ── Auto-detect floor count ──────────────────────────────────────
        detected_floors = _detect_floors_from_text(geometries, classifications)
        if detected_floors and detected_floors > 1:
            logger.info("  Floor count detected from text: %d", detected_floors)

        if detected_floors is None and ai_helper:
            for c in classifications:
                if c.page_type in (PageType.GENERAL_NOTES, PageType.ELEVATION):
                    detected_floors = ai_helper.detect_floor_count(c.page_num)
                    if detected_floors and detected_floors > 1:
                        logger.info("  Floor count detected by AI (page %d): %d",
                                    c.page_num, detected_floors)
                        break

        effective_floors = floors if floors > 1 else (detected_floors or 1)
        logger.info("  Effective floor count: %d (cli=%d, detected=%s)",
                    effective_floors, floors, detected_floors)

        # ────────────────────────────────────────────────────────────────────
        #  PASO 3 : Extraer tablas de schedules
        # ────────────────────────────────────────────────────────────────────
        t0 = _step_header(3, "Extraccion de tablas (schedules)")
        tables = extract_all_tables(geometries, classifications, ai_helper=ai_helper)

        total_rows = sum(len(t.rows) for t in tables)
        if tables:
            for t in tables:
                logger.info(
                    "    pg %2d  |  %-22s  |  %d filas  |  cols: %s",
                    t.page_num, t.table_type, len(t.rows), ", ".join(t.headers),
                )
        else:
            logger.info("    Ninguna tabla de schedule detectada")
        _step_done(t0, f"{len(tables)} tablas, {total_rows} filas")

        if debug:
            _save_json(out_dir / "debug_03_tables.json", [
                {"page": t.page_num, "type": t.table_type, "rows": len(t.rows),
                 "headers": t.headers,
                 "data": [{"mark": r.mark, "size": r.size, "qty": r.qty,
                           "length_ft": r.length_ft} for r in t.rows]}
                for t in tables
            ])

        # ────────────────────────────────────────────────────────────────────
        #  PASO 4 : Detectar perfiles de acero en texto
        # ────────────────────────────────────────────────────────────────────
        t0 = _step_header(4, "Deteccion de perfiles de acero (regex)")
        all_profiles: dict[int, list] = {}
        total_profiles = 0

        PRIMARY_TYPES = {PageType.FRAMING_PLAN, PageType.BRACE_ELEVATION}
        SECONDARY_TYPES = {PageType.ELEVATION, PageType.SCHEDULE}
        page_type_map = {c.page_num: c.page_type for c in classifications}

        for geom in geometries:
            pt = page_type_map.get(geom.page_num, PageType.UNKNOWN)
            if pt not in PRIMARY_TYPES and pt not in SECONDARY_TYPES:
                continue  # skip connection details, section details, general notes
            profiles = detect_profiles(geom.words, geom.page_num)
            if profiles:
                all_profiles[geom.page_num] = profiles
                total_profiles += len(profiles)

        family_counts = Counter()
        for profs in all_profiles.values():
            for p in profs:
                family_counts[p.family.value] += 1

        logger.info("  Perfiles detectados: %d en %d paginas", total_profiles, len(all_profiles))
        for fam, cnt in sorted(family_counts.items(), key=lambda x: -x[1]):
            logger.info("    %-10s : %d ocurrencias", fam, cnt)

        unique_desig = set()
        for profs in all_profiles.values():
            for p in profs:
                unique_desig.add(p.designation)
        logger.info("  Designaciones unicas: %d", len(unique_desig))
        _step_done(t0, f"{total_profiles} perfiles, {len(unique_desig)} unicos")

        if debug:
            prof_data = {}
            for pnum, profs in all_profiles.items():
                prof_data[str(pnum)] = [
                    {"designation": p.designation, "family": p.family.value,
                     "weight_plf": p.weight_plf}
                    for p in profs
                ]
            _save_json(out_dir / "debug_04_profiles.json", prof_data)

        # ────────────────────────────────────────────────────────────────────
        #  PASO 5 : Calibrar escala (px -> pies)
        # ────────────────────────────────────────────────────────────────────
        t0 = _step_header(5, "Calibracion de escala")
        page_types = {c.page_num: c.page_type.value for c in classifications}
        scales = calibrate_all_pages(geometries, page_types=page_types)
        result.scale_info = scales

        if scales:
            for s in scales:
                logger.info(
                    "    pg %2d  |  %.2f px/ft  |  fuente: %-16s  |  conf=%.2f",
                    s.page_num, s.px_per_foot, s.source, s.confidence,
                )
        else:
            logger.warning("  No se pudo calibrar escala en ninguna pagina — usando default")
        _step_done(t0, f"escala calibrada en {len(scales)}/{len(geometries)} paginas")

        if debug:
            _save_json(out_dir / "debug_05_scales.json", [
                {"page": s.page_num, "px_per_foot": round(s.px_per_foot, 4),
                 "source": s.source, "confidence": round(s.confidence, 3)}
                for s in scales
            ])

        # ────────────────────────────────────────────────────────────────────
        #  PASO 6 : Emparejar perfiles con geometria (STRtree)
        # ────────────────────────────────────────────────────────────────────
        t0 = _step_header(6, "Emparejamiento espacial (perfil <-> linea)")
        framing_pages = {
            c.page_num for c in classifications if c.page_type == PageType.FRAMING_PLAN
        }
        matches = match_all_pages(all_profiles, geometries, scales, framing_pages=framing_pages)

        matched_with_line = sum(1 for m in matches if m.line is not None)
        cat_counts = Counter(m.category.value for m in matches)
        logger.info("  Emparejados con linea: %d / %d  (%.0f%%)",
                     matched_with_line, len(matches),
                     100 * matched_with_line / max(len(matches), 1))
        for cat, cnt in sorted(cat_counts.items(), key=lambda x: -x[1]):
            logger.info("    %-8s : %d", cat, cnt)
        _step_done(t0, f"{matched_with_line}/{len(matches)} con linea")

        if debug:
            _save_json(out_dir / "debug_06_matches.json", [
                {"designation": m.profile.designation, "category": m.category.value,
                 "length_ft": round(m.length_ft, 2) if m.length_ft else None,
                 "length_source": m.length_source, "grid": m.grid_location,
                 "page": m.page_num, "has_line": m.line is not None}
                for m in matches
            ])

        # ────────────────────────────────────────────────────────────────────
        #  PASO 7 : Calcular cantidades (AISC lookup + peso)
        # ────────────────────────────────────────────────────────────────────
        t0 = _step_header(7, "Calculo de cantidades y pesos")
        aisc_db = load_aisc_database()
        logger.info("  Base AISC cargada: %d perfiles", len(aisc_db))

        items_geom = process_matched_elements(matches, aisc_db)
        items_tables = process_schedule_tables(tables, aisc_db)
        logger.info("  Items de geometria : %d", len(items_geom))
        logger.info("  Items de tablas    : %d", len(items_tables))

        all_items = _merge_items(items_geom, items_tables)
        all_items = _deduplicate_items(all_items, page_types)

        # Apply floor multiplier to framing items
        if effective_floors > 1:
            for item in all_items:
                pt = page_types.get(item.page_num, "")
                if pt in ("FRAMING_PLAN", "BRACE_ELEVATION"):
                    item.count *= effective_floors
                    item.total_lbs *= effective_floors
                    item.total_tons *= effective_floors
            logger.info("Applied floor multiplier: %dx for framing items", effective_floors)

        result.items = all_items
        result.total_items = len(all_items)
        result.total_tons = sum(i.total_tons for i in all_items)

        logger.info("  Items totales (merged): %d", len(all_items))
        logger.info("  Peso total : %.2f tons  (%.0f lbs)",
                     result.total_tons, result.total_tons * 2000)

        # breakdown by family
        fam_tons: dict[str, float] = {}
        fam_count: dict[str, int] = {}
        for it in all_items:
            f = it.family.value
            fam_tons[f] = fam_tons.get(f, 0.0) + it.total_tons
            fam_count[f] = fam_count.get(f, 0) + 1
        logger.info("  Desglose por familia:")
        for f in sorted(fam_tons, key=lambda x: -fam_tons[x]):
            logger.info("    %-10s : %4d items  |  %8.2f tons", f, fam_count[f], fam_tons[f])

        _step_done(t0, f"{len(all_items)} items, {result.total_tons:.2f} tons")

        if debug:
            _save_json(out_dir / "debug_07_items.json", [
                _item_to_dict(i) for i in all_items
            ])

        # ────────────────────────────────────────────────────────────────────
        #  PASO 8 : Validacion
        # ────────────────────────────────────────────────────────────────────
        t0 = _step_header(8, "Validacion de resultados")
        issues = validate_items(all_items, scales)
        result.validation_issues = issues

        sev_counts = Counter(i.severity for i in issues)
        for sev in ("ERROR", "WARNING", "INFO"):
            if sev_counts.get(sev, 0):
                logger.info("    %-8s : %d", sev, sev_counts[sev])

        for issue in issues:
            if issue.severity == "ERROR":
                logger.warning("  [ERROR]   %s", issue.message)
            elif issue.severity == "WARNING":
                logger.info("  [WARNING] %s", issue.message)
            else:
                logger.info("  [INFO]    %s", issue.message)

        report_path = out_dir / "validation_report.txt"
        write_validation_report(issues, str(report_path), items=all_items)
        logger.info("  Reporte guardado: %s", report_path.name)
        _step_done(t0, f"{sev_counts.get('ERROR',0)} errores, {sev_counts.get('WARNING',0)} warnings")

        # ────────────────────────────────────────────────────────────────────
        #  PASO 9 : Escritura de resultados (XLSX + CSV + JSON)
        # ────────────────────────────────────────────────────────────────────
        t0 = _step_header(9, "Generacion de archivos de salida")

        summary = aggregate_summary(all_items)

        # -- 9a: XLSX
        xlsx_path = out_dir / "steel_takeoff.xlsx"
        _write_excel(all_items, summary, str(xlsx_path))
        logger.info("  [XLSX] %s", xlsx_path.name)

        # -- 9b: CSV (detalle + resumen)
        csv_detail_path = out_dir / "steel_takeoff_detail.csv"
        csv_summary_path = out_dir / "steel_takeoff_summary.csv"
        _write_csv_detail(all_items, str(csv_detail_path))
        _write_csv_summary(summary, str(csv_summary_path))
        logger.info("  [CSV]  %s  (%d filas)", csv_detail_path.name, len(all_items))
        logger.info("  [CSV]  %s  (%d filas)", csv_summary_path.name, len(summary["by_designation"]))

        # -- 9c: JSON completo
        json_path = out_dir / "steel_takeoff.json"
        _write_full_json(result, summary, str(json_path))
        logger.info("  [JSON] %s", json_path.name)

        _step_done(t0, "XLSX + 2 CSV + JSON generados")

        # ────────────────────────────────────────────────────────────────────
        #  RESUMEN FINAL
        # ────────────────────────────────────────────────────────────────────
        elapsed_total = time.time() - pipeline_t0

        if ai_helper:
            stats = ai_helper.get_stats()
            result.api_calls_used = stats["api_calls"]
            result.api_tokens_used = stats["tokens_used"]

        logger.info("")
        _banner("PIPELINE COMPLETADO")
        logger.info("  Tiempo total       : %.1f s", elapsed_total)
        logger.info("  Paginas procesadas : %d", len(geometries))
        logger.info("  Perfiles detectados: %d", total_profiles)
        logger.info("  Items finales      : %d", result.total_items)
        logger.info("  Designaciones unicas: %d", len(set(i.designation for i in all_items)))
        logger.info("  Peso total         : %.2f tons  (%.0f lbs)",
                     result.total_tons, result.total_tons * 2000)
        logger.info("  Validacion         : %d errores, %d warnings",
                     sev_counts.get("ERROR", 0), sev_counts.get("WARNING", 0))
        if ai_helper:
            logger.info("  API calls          : %d  (tokens: %s)",
                         result.api_calls_used, f"{result.api_tokens_used:,}")
        logger.info("")
        logger.info("  Archivos generados:")
        logger.info("    -> %s", xlsx_path.resolve())
        logger.info("    -> %s", csv_detail_path.resolve())
        logger.info("    -> %s", csv_summary_path.resolve())
        logger.info("    -> %s", json_path.resolve())
        logger.info("    -> %s", report_path.resolve())
        _banner("FIN", char="=")

    finally:
        if ai_helper:
            ai_helper.close()

    return result


# ═══════════════════════════════════════════════════════════════════════════════
#  UTILIDADES INTERNAS
# ═══════════════════════════════════════════════════════════════════════════════

def _merge_items(
    geometry_items: list[SteelItem],
    table_items: list[SteelItem],
) -> list[SteelItem]:
    """Merge items; table data is authoritative when duplicated."""
    all_items = list(table_items)
    table_marks = {(i.designation, i.grid_location) for i in table_items}

    added = 0
    for item in geometry_items:
        if (item.designation, item.grid_location) not in table_marks:
            all_items.append(item)
            added += 1

    logger.debug(
        "  Merge: %d de tablas + %d nuevos de geometria (%d ya en tablas) = %d total",
        len(table_items), added, len(geometry_items) - added, len(all_items),
    )
    return all_items


def _deduplicate_items(
    items: list[SteelItem],
    page_types: dict[int, str],
) -> list[SteelItem]:
    """Remove duplicate items that appear on multiple page types.

    For each designation, if items exist on a PRIMARY page type (FRAMING_PLAN,
    BRACE_ELEVATION), discard ALL items from SECONDARY page types for that
    designation.  Schedule items are always kept.
    """
    from collections import defaultdict

    PRIMARY = {"FRAMING_PLAN", "BRACE_ELEVATION"}

    by_desig: dict[str, list[SteelItem]] = defaultdict(list)
    for item in items:
        by_desig[item.designation].append(item)

    deduped: list[SteelItem] = []
    removed = 0

    for desig, group in by_desig.items():
        schedule = [i for i in group if page_types.get(i.page_num) == "SCHEDULE"]
        primary = [i for i in group if page_types.get(i.page_num) in PRIMARY]
        secondary = [i for i in group
                     if page_types.get(i.page_num) not in PRIMARY
                     and page_types.get(i.page_num) != "SCHEDULE"]

        deduped.extend(schedule)
        if primary:
            deduped.extend(primary)
            removed += len(secondary)  # discard all secondary
        else:
            deduped.extend(secondary)  # no primary source, keep secondary

    logger.info(
        "Dedup: %d -> %d items (%d secondary removed)",
        len(items), len(deduped), removed,
    )
    return deduped


def _item_to_dict(item: SteelItem) -> dict:
    return {
        "designation": item.designation,
        "family": item.family.value,
        "category": item.category.value,
        "length_ft": round(item.length_ft, 2),
        "weight_plf": round(item.weight_plf, 2),
        "total_lbs": round(item.total_lbs, 2),
        "total_tons": round(item.total_tons, 4),
        "page_num": item.page_num,
        "grid_location": item.grid_location,
        "count": item.count,
    }


def _save_json(path: Path, data) -> None:
    try:
        with open(path, "w") as f:
            json.dump(data, f, indent=2, default=str, ensure_ascii=False)
        logger.debug("  Guardado: %s", path.name)
    except Exception as e:
        logger.error("  Error guardando %s: %s", path, e)


# ═══════════════════════════════════════════════════════════════════════════════
#  ESCRITURA JSON COMPLETO
# ═══════════════════════════════════════════════════════════════════════════════

def _write_full_json(result: TakeoffResult, summary: dict, path: str) -> None:
    """Write complete takeoff result to a single JSON file."""
    data = {
        "meta": {
            "total_items": result.total_items,
            "total_tons": round(result.total_tons, 4),
            "total_lbs": round(result.total_tons * 2000, 2),
            "unique_designations": len(set(i.designation for i in result.items)),
            "api_calls_used": result.api_calls_used,
            "api_tokens_used": result.api_tokens_used,
        },
        "summary": summary,
        "page_classifications": [
            {
                "page_num": c.page_num,
                "type": c.page_type.value,
                "confidence": round(c.confidence, 3),
                "sheet_id": c.sheet_id,
                "title": c.title,
            }
            for c in result.page_classifications
        ],
        "scale_info": [
            {
                "page_num": s.page_num,
                "px_per_foot": round(s.px_per_foot, 4),
                "source": s.source,
                "confidence": round(s.confidence, 3),
            }
            for s in result.scale_info
        ],
        "items": [_item_to_dict(i) for i in result.items],
        "validation_issues": [
            {
                "severity": v.severity,
                "message": v.message,
                "page_num": v.page_num,
                "element": v.element,
            }
            for v in result.validation_issues
        ],
    }
    with open(path, "w") as f:
        json.dump(data, f, indent=2, default=str, ensure_ascii=False)


# ═══════════════════════════════════════════════════════════════════════════════
#  ESCRITURA CSV
# ═══════════════════════════════════════════════════════════════════════════════

_CSV_DETAIL_HEADERS = [
    "designation", "family", "category", "length_ft", "weight_plf",
    "total_lbs", "total_tons", "page_num", "grid_location", "count",
]

_CSV_SUMMARY_HEADERS = [
    "designation", "family", "category", "count", "total_length_ft",
    "weight_plf", "total_lbs", "total_tons",
]


def _write_csv_detail(items: list[SteelItem], path: str) -> None:
    """Write per-item detail CSV."""
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(_CSV_DETAIL_HEADERS)
        for it in items:
            w.writerow([
                it.designation,
                it.family.value,
                it.category.value,
                round(it.length_ft, 2),
                round(it.weight_plf, 2),
                round(it.total_lbs, 2),
                round(it.total_tons, 4),
                it.page_num,
                it.grid_location,
                it.count,
            ])


def _write_csv_summary(summary: dict, path: str) -> None:
    """Write aggregated summary CSV."""
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(_CSV_SUMMARY_HEADERS)
        for entry in summary.get("by_designation", []):
            w.writerow([
                entry["designation"],
                entry["family"],
                entry["category"],
                entry["count"],
                round(entry["total_length_ft"], 2),
                round(entry["weight_plf"], 2),
                round(entry["total_lbs"], 2),
                round(entry["total_tons"], 4),
            ])
        # Grand total row
        w.writerow([
            "GRAND TOTAL", "", "",
            summary.get("total_items", 0),
            "", "",
            round(summary.get("total_lbs", 0), 2),
            round(summary.get("total_tons", 0), 4),
        ])


# ═══════════════════════════════════════════════════════════════════════════════
#  ESCRITURA XLSX
# ═══════════════════════════════════════════════════════════════════════════════

def _write_excel(items: list[SteelItem], summary: dict, path: str) -> None:
    """Write steel items to formatted Excel workbook."""
    wb = Workbook()

    # Styles
    hdr_font = Font(name="Calibri", bold=True, size=11, color="FFFFFF")
    hdr_fill = PatternFill(start_color="2F5496", end_color="2F5496", fill_type="solid")
    hdr_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
    border = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin"),
    )
    fmt2 = "#,##0.00"
    fmt0 = "#,##0"

    detail_cols = [
        ("Designation", 18), ("Family", 12), ("Category", 10),
        ("Length (ft)", 12), ("Weight (plf)", 12), ("Total (lbs)", 14),
        ("Total (tons)", 12), ("Page", 8), ("Grid Location", 14),
    ]

    def _write_detail(ws, sheet_items: list[SteelItem], title: str):
        ws.title = title
        for ci, (h, w) in enumerate(detail_cols, 1):
            cell = ws.cell(row=1, column=ci, value=h)
            cell.font, cell.fill, cell.alignment, cell.border = hdr_font, hdr_fill, hdr_align, border
            ws.column_dimensions[get_column_letter(ci)].width = w
        for ri, it in enumerate(sheet_items, 2):
            vals = [it.designation, it.family.value, it.category.value,
                    it.length_ft, it.weight_plf, it.total_lbs, it.total_tons,
                    it.page_num, it.grid_location]
            for ci, v in enumerate(vals, 1):
                c = ws.cell(row=ri, column=ci, value=v)
                c.border = border
                if isinstance(v, float):
                    c.number_format = fmt2
        # Totals row
        if sheet_items:
            tr = len(sheet_items) + 2
            ws.cell(row=tr, column=1, value="SUBTOTAL").font = Font(bold=True)
            ws.cell(row=tr, column=6, value=sum(i.total_lbs for i in sheet_items)).font = Font(bold=True)
            ws.cell(row=tr, column=6).number_format = fmt0
            ws.cell(row=tr, column=7, value=sum(i.total_tons for i in sheet_items)).font = Font(bold=True)
            ws.cell(row=tr, column=7).number_format = fmt2
        ws.freeze_panes = "A2"
        if sheet_items:
            ws.auto_filter.ref = f"A1:{get_column_letter(len(detail_cols))}{len(sheet_items)+1}"

    # Beams
    beams = [i for i in items if i.category == ElementCategory.BEAM]
    _write_detail(wb.active, beams, "Beams")

    # Columns
    cols = [i for i in items if i.category == ElementCategory.COLUMN]
    _write_detail(wb.create_sheet(), cols, "Columns")

    # ColdFormed / Braces
    cold = [i for i in items
            if i.family in (ShapeFamily.HSS_RECT, ShapeFamily.HSS_ROUND, ShapeFamily.PIPE)
            or i.category == ElementCategory.BRACE]
    _write_detail(wb.create_sheet(), cold, "ColdFormed")

    # Plates
    plates = [i for i in items if i.family == ShapeFamily.PL]
    _write_detail(wb.create_sheet(), plates, "Plates")

    # Summary sheet
    ws_s = wb.create_sheet("Summary")
    scols = [
        ("Designation", 18), ("Family", 12), ("Category", 10), ("Count", 8),
        ("Total Length (ft)", 16), ("Weight (plf)", 12),
        ("Total (lbs)", 14), ("Total (tons)", 12),
    ]
    for ci, (h, w) in enumerate(scols, 1):
        cell = ws_s.cell(row=1, column=ci, value=h)
        cell.font, cell.fill, cell.alignment, cell.border = hdr_font, hdr_fill, hdr_align, border
        ws_s.column_dimensions[get_column_letter(ci)].width = w

    for ri, entry in enumerate(summary["by_designation"], 2):
        vals = [entry["designation"], entry["family"], entry["category"],
                entry["count"], entry["total_length_ft"], entry["weight_plf"],
                entry["total_lbs"], entry["total_tons"]]
        for ci, v in enumerate(vals, 1):
            c = ws_s.cell(row=ri, column=ci, value=v)
            c.border = border
            if isinstance(v, float):
                c.number_format = fmt2
            elif isinstance(v, int):
                c.number_format = fmt0

    tr = len(summary["by_designation"]) + 3
    ws_s.cell(row=tr, column=1, value="GRAND TOTAL").font = Font(bold=True, size=12)
    ws_s.cell(row=tr, column=4, value=summary["total_items"]).font = Font(bold=True)
    ws_s.cell(row=tr, column=7, value=summary["total_lbs"]).font = Font(bold=True)
    ws_s.cell(row=tr, column=7).number_format = fmt0
    ws_s.cell(row=tr, column=8, value=summary["total_tons"]).font = Font(bold=True)
    ws_s.cell(row=tr, column=8).number_format = fmt2
    ws_s.freeze_panes = "A2"

    wb.save(path)
