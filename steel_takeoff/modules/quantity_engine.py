"""Module 7: AISC lookup and weight computation engine."""

from __future__ import annotations

import csv
import logging
import re
from pathlib import Path
from typing import Optional

from ..config import AISC_CSV_PATH, STEEL_DENSITY_PCI
from ..models import (
    AISCShape,
    ElementCategory,
    MatchedElement,
    ScheduleTable,
    ShapeFamily,
    SteelItem,
)

logger = logging.getLogger(__name__)


def _normalize_aisc_key(designation: str) -> str:
    """Normalize a designation for AISC lookup.

    Strips spaces, uppercases, normalizes X separators.
    """
    s = designation.strip().upper()
    s = re.sub(r"\s+", "", s)
    s = re.sub(r"(?<=[0-9])\s*[xX]\s*(?=[0-9])", "X", s)
    return s


def load_aisc_database(csv_path: Optional[Path] = None) -> dict[str, AISCShape]:
    """Load AISC shapes database from CSV.

    Returns dict keyed by normalized designation.
    """
    if csv_path is None:
        csv_path = AISC_CSV_PATH

    db: dict[str, AISCShape] = {}

    try:
        with open(csv_path, "r", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                designation = row.get("designation", "").strip()
                if not designation:
                    continue

                family_str = row.get("family", "W").strip()
                try:
                    family = ShapeFamily(family_str)
                except ValueError:
                    family = ShapeFamily.W

                try:
                    weight_plf = float(row.get("weight_plf", "0"))
                except (ValueError, TypeError):
                    weight_plf = 0.0

                try:
                    depth_in = float(row.get("depth_in", "0"))
                except (ValueError, TypeError):
                    depth_in = 0.0

                try:
                    width_in = float(row.get("width_in", "0"))
                except (ValueError, TypeError):
                    width_in = 0.0

                try:
                    area_in2 = float(row.get("area_in2", "0"))
                except (ValueError, TypeError):
                    area_in2 = 0.0

                try:
                    ix = float(row.get("ix", "0"))
                except (ValueError, TypeError):
                    ix = 0.0

                try:
                    iy = float(row.get("iy", "0"))
                except (ValueError, TypeError):
                    iy = 0.0

                key = _normalize_aisc_key(designation)
                db[key] = AISCShape(
                    designation=designation,
                    family=family,
                    weight_plf=weight_plf,
                    depth_in=depth_in,
                    width_in=width_in,
                    area_in2=area_in2,
                    ix=ix,
                    iy=iy,
                )

        logger.info("Loaded %d shapes from AISC database", len(db))
    except FileNotFoundError:
        logger.error("AISC database not found: %s", csv_path)
    except Exception as e:
        logger.error("Error loading AISC database: %s", e)

    return db


def _parse_plate_dimensions(designation: str) -> Optional[tuple[float, float, float]]:
    """Parse plate designation into (thickness_in, width_in, length_in).

    Handles: PL1/2X12, PL3/8X6X24, PL0.5X12
    """
    s = designation.upper().replace("PL", "").strip()
    parts = re.split(r"[Xx]", s)

    if len(parts) < 2:
        return None

    dims: list[float] = []
    for part in parts:
        part = part.strip()
        # Handle fractions like 1/2, 3/8
        frac_match = re.match(r"^(\d+)/(\d+)$", part)
        if frac_match:
            dims.append(int(frac_match.group(1)) / int(frac_match.group(2)))
        else:
            try:
                dims.append(float(part))
            except ValueError:
                return None

    if len(dims) == 2:
        # PL thickness x width, assume length = 12" (1 foot)
        return dims[0], dims[1], 12.0
    elif len(dims) >= 3:
        return dims[0], dims[1], dims[2]

    return None


def compute_item_weight(
    designation: str,
    family: ShapeFamily,
    length_ft: float,
    weight_plf: Optional[float],
    aisc_db: dict[str, AISCShape],
) -> tuple[float, float, float]:
    """Compute weight for a single steel item.

    Returns (weight_plf, total_lbs, total_tons).
    """
    # ── Plates: special weight calculation ──────────────────────────────────
    if family == ShapeFamily.PL:
        plate_dims = _parse_plate_dimensions(designation)
        if plate_dims:
            thickness, width, length = plate_dims
            # If we have a real length from geometry, use it
            if length_ft and length_ft > 0:
                length = length_ft * 12.0  # convert to inches
            total_lbs = thickness * width * length * STEEL_DENSITY_PCI
            total_tons = total_lbs / 2000.0
            # Compute equivalent plf
            if length > 0:
                weight_plf_calc = total_lbs / (length / 12.0)
            else:
                weight_plf_calc = 0.0
            return weight_plf_calc, total_lbs, total_tons

    # ── Standard shapes: look up AISC database ─────────────────────────────
    key = _normalize_aisc_key(designation)
    aisc_shape = aisc_db.get(key)

    # Determine weight per linear foot
    if weight_plf and weight_plf > 0:
        final_plf = weight_plf
    elif aisc_shape and aisc_shape.weight_plf > 0:
        final_plf = aisc_shape.weight_plf
    else:
        # Try to extract from designation (W18X35 → 35 plf)
        m = re.search(r"[Xx](\d+\.?\d*)$", designation)
        if m:
            try:
                final_plf = float(m.group(1))
            except ValueError:
                final_plf = 0.0
        else:
            final_plf = 0.0
            logger.warning("No weight data for %s", designation)

    # Compute total weight
    effective_length = length_ft if length_ft and length_ft > 0 else 0.0
    total_lbs = final_plf * effective_length
    total_tons = total_lbs / 2000.0

    return final_plf, total_lbs, total_tons


def process_matched_elements(
    matches: list[MatchedElement],
    aisc_db: Optional[dict[str, AISCShape]] = None,
) -> list[SteelItem]:
    """Convert matched elements into weighted steel items."""
    if aisc_db is None:
        aisc_db = load_aisc_database()

    items: list[SteelItem] = []
    unresolved: set[str] = set()

    for match in matches:
        designation = match.profile.designation
        family = match.profile.family
        length_ft = match.length_ft or 0.0

        weight_plf, total_lbs, total_tons = compute_item_weight(
            designation=designation,
            family=family,
            length_ft=length_ft,
            weight_plf=match.profile.weight_plf,
            aisc_db=aisc_db,
        )

        # Track unresolved designations
        key = _normalize_aisc_key(designation)
        if key not in aisc_db and family != ShapeFamily.PL:
            unresolved.add(designation)

        items.append(SteelItem(
            designation=designation,
            family=family,
            category=match.category,
            length_ft=length_ft,
            weight_plf=weight_plf,
            total_lbs=total_lbs,
            total_tons=total_tons,
            page_num=match.page_num,
            grid_location=match.grid_location,
        ))

    if unresolved:
        logger.warning(
            "%d unresolved designations: %s",
            len(unresolved), sorted(unresolved)[:20],
        )

    # Filter zero-weight items (no line matched, no length)
    before_count = len(items)
    items = [i for i in items if i.total_lbs > 0 or i.family == ShapeFamily.PL]
    filtered_count = before_count - len(items)
    if filtered_count:
        logger.info("Filtered %d zero-weight items", filtered_count)

    total_tons = sum(item.total_tons for item in items)
    logger.info(
        "Processed %d items: %.2f total tons", len(items), total_tons,
    )
    return items


def process_schedule_tables(
    tables: list[ScheduleTable],
    aisc_db: Optional[dict[str, AISCShape]] = None,
) -> list[SteelItem]:
    """Convert schedule table rows into steel items."""
    if aisc_db is None:
        aisc_db = load_aisc_database()

    items: list[SteelItem] = []

    for table in tables:
        for row in table.rows:
            if not row.size:
                continue

            # Determine family from designation
            designation = _normalize_aisc_key(row.size)
            family = _detect_family(designation)

            # Determine category from table type
            if "column" in table.table_type.lower():
                category = ElementCategory.COLUMN
            elif "brace" in table.table_type.lower():
                category = ElementCategory.BRACE
            else:
                category = ElementCategory.BEAM

            weight_plf, total_lbs, total_tons = compute_item_weight(
                designation=designation,
                family=family,
                length_ft=row.length_ft,
                weight_plf=row.weight_plf if row.weight_plf > 0 else None,
                aisc_db=aisc_db,
            )

            for _ in range(row.qty):
                items.append(SteelItem(
                    designation=designation,
                    family=family,
                    category=category,
                    length_ft=row.length_ft,
                    weight_plf=weight_plf,
                    total_lbs=total_lbs,
                    total_tons=total_tons,
                    page_num=table.page_num,
                    grid_location=row.mark,
                ))

    logger.info("Processed %d items from schedule tables", len(items))
    return items


def _detect_family(designation: str) -> ShapeFamily:
    """Detect shape family from designation string."""
    d = designation.upper()
    if d.startswith("W") and "X" in d and not d.startswith("WT"):
        return ShapeFamily.W
    elif d.startswith("HSS"):
        # Check if round (only 2 dimensions with decimal)
        parts = d.replace("HSS", "").split("X")
        if len(parts) == 2 and "." in parts[0]:
            return ShapeFamily.HSS_ROUND
        return ShapeFamily.HSS_RECT
    elif d.startswith("L"):
        return ShapeFamily.L
    elif d.startswith("MC"):
        return ShapeFamily.MC
    elif d.startswith("C") and not d.startswith("MC"):
        return ShapeFamily.C
    elif d.startswith("WT"):
        return ShapeFamily.WT
    elif d.startswith("PL"):
        return ShapeFamily.PL
    elif d.startswith("PIPE"):
        return ShapeFamily.PIPE
    return ShapeFamily.W  # default


def aggregate_summary(items: list[SteelItem]) -> dict:
    """Aggregate items by designation and category for summary."""
    summary: dict[tuple[str, str], dict] = {}

    for item in items:
        key = (item.designation, item.category.value)
        if key not in summary:
            summary[key] = {
                "designation": item.designation,
                "family": item.family.value,
                "category": item.category.value,
                "count": 0,
                "total_length_ft": 0.0,
                "weight_plf": item.weight_plf,
                "total_lbs": 0.0,
                "total_tons": 0.0,
            }
        entry = summary[key]
        entry["count"] += item.count
        entry["total_length_ft"] += item.length_ft
        entry["total_lbs"] += item.total_lbs
        entry["total_tons"] += item.total_tons

    return {
        "by_designation": sorted(summary.values(), key=lambda x: x["total_tons"], reverse=True),
        "total_items": sum(v["count"] for v in summary.values()),
        "total_tons": sum(v["total_tons"] for v in summary.values()),
        "total_lbs": sum(v["total_lbs"] for v in summary.values()),
        "unique_designations": len(summary),
    }
