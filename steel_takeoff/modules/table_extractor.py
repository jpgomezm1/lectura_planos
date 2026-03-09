"""Module 4: Extract schedule tables from PDF pages.

Extracts structured data from column schedules, connection schedules,
lintel schedules, and base plate schedules.
"""

from __future__ import annotations

import logging
import re
from typing import Optional

from ..models import (
    BBox,
    PageClassification,
    PageGeometry,
    PageType,
    ScheduleRow,
    ScheduleTable,
    TextWord,
)

logger = logging.getLogger(__name__)

# Header patterns to identify table columns
# These match both individual words and multi-word headers
_HEADER_PATTERNS = {
    "MARK": re.compile(r"(?:MARK|MEMBER|TAG|ID|NO\.?|DESIGNATION)", re.IGNORECASE),
    "SIZE": re.compile(r"(?:SIZE|SECTION|SHAPE|MEMBER\s*SIZE|PROFILE)", re.IGNORECASE),
    "QTY": re.compile(r"(?:QTY|QUANTITY|NO\.?\s*(?:OF)?|COUNT|#|PCS)", re.IGNORECASE),
    "LENGTH": re.compile(r"(?:LENGTH|LEN|HT\.?|HEIGHT|SPAN)", re.IGNORECASE),
    "WEIGHT": re.compile(r"(?:WEIGHT|WT\.?|PLF|LBS?/?FT|UNIT\s*WT)", re.IGNORECASE),
    "REMARKS": re.compile(r"(?:REMARKS?|NOTES?|COMMENT|DESC)", re.IGNORECASE),
}
# Strong signal headers: if only 1 match but it's one of these, accept it
_STRONG_HEADERS = {"SIZE", "MARK"}

# Table type detection patterns
_TABLE_TYPE_PATTERNS = {
    "column_schedule": re.compile(r"COLUMN\s+SCHEDULE", re.IGNORECASE),
    "connection_schedule": re.compile(r"CONNECTION\s+SCHEDULE", re.IGNORECASE),
    "lintel_schedule": re.compile(r"LINTEL\s+SCHEDULE", re.IGNORECASE),
    "base_plate_schedule": re.compile(r"BASE\s+PLATE\s+SCHEDULE", re.IGNORECASE),
    "beam_schedule": re.compile(r"BEAM\s+SCHEDULE", re.IGNORECASE),
    "joist_schedule": re.compile(r"JOIST\s+SCHEDULE", re.IGNORECASE),
    "member_schedule": re.compile(r"MEMBER\s+SCHEDULE", re.IGNORECASE),
}


def _looks_like_steel_designation(text: str) -> bool:
    """Check if text looks like a steel profile designation."""
    t = text.strip().upper()
    # Must start with a known steel prefix
    prefixes = ("W", "HSS", "L", "C", "MC", "WT", "PL", "PIPE", "HP")
    if not any(t.startswith(p) for p in prefixes):
        return False
    # Must contain at least one digit
    if not any(c.isdigit() for c in t):
        return False
    # Must not be too long (designations are typically < 20 chars)
    if len(t) > 25:
        return False
    return True


def _is_valid_schedule_row(mark: str, size: str) -> bool:
    """Filter garbage rows from schedule extraction."""
    # Reject if mark looks like a sentence (>3 words)
    if len(mark.split()) > 3:
        return False
    # Reject if size has no digits at all
    if size and not any(c.isdigit() for c in size):
        return False
    return True


def _parse_ai_table_rows(ai_rows: list[dict]) -> list[ScheduleRow]:
    """Convert AI-extracted rows to ScheduleRow objects with validation."""
    rows = []
    for row in ai_rows:
        mark = row.get("mark", "").strip()
        size = row.get("size", "").strip()
        if size == "-" or not size:
            continue
        # Validate size looks like a steel designation
        if not _looks_like_steel_designation(size):
            continue
        if not _is_valid_schedule_row(mark, size):
            continue
        qty_str = row.get("qty", "1").strip()
        try:
            qty = int(re.sub(r"[^\d]", "", qty_str) or "1")
        except ValueError:
            qty = 1
        length_str = row.get("length", "0").strip()
        length_ft = _parse_length(length_str)
        weight_str = row.get("weight", "0").strip()
        try:
            weight_plf = float(re.sub(r"[^\d.]", "", weight_str) or "0")
        except ValueError:
            weight_plf = 0.0
        rows.append(ScheduleRow(
            mark=mark, size=size, qty=qty,
            length_ft=length_ft, weight_plf=weight_plf,
            remarks=row.get("remarks", ""),
        ))
    return rows


def _cluster_by_y(words: list[TextWord], tolerance: float = 5.0) -> list[list[TextWord]]:
    """Cluster words into rows based on y-coordinate proximity."""
    if not words:
        return []

    sorted_words = sorted(words, key=lambda w: w.bbox.center_y)
    rows: list[list[TextWord]] = []
    current_row: list[TextWord] = [sorted_words[0]]
    current_y = sorted_words[0].bbox.center_y

    for word in sorted_words[1:]:
        if abs(word.bbox.center_y - current_y) <= tolerance:
            current_row.append(word)
        else:
            # Sort current row by x
            current_row.sort(key=lambda w: w.bbox.x0)
            rows.append(current_row)
            current_row = [word]
            current_y = word.bbox.center_y

    if current_row:
        current_row.sort(key=lambda w: w.bbox.x0)
        rows.append(current_row)

    return rows


def _detect_table_type(text: str) -> str:
    """Detect what type of schedule table this is."""
    for table_type, pattern in _TABLE_TYPE_PATTERNS.items():
        if pattern.search(text):
            return table_type
    return "unknown_schedule"


def _find_header_row(rows: list[list[TextWord]]) -> Optional[int]:
    """Find the row index that contains table headers."""
    for i, row in enumerate(rows):
        row_text = " ".join(w.text.strip().upper() for w in row)
        matches = 0
        matched_headers: set[str] = set()
        for header_name, pattern in _HEADER_PATTERNS.items():
            # Check individual words
            found = False
            for word in row:
                if pattern.search(word.text.strip()):
                    found = True
                    break
            # Also check full row text (for multi-word headers like "MEMBER SIZE")
            if not found and pattern.search(row_text):
                found = True
            if found:
                matches += 1
                matched_headers.add(header_name)
        # Accept 2+ matches, or 1 match if it's a strong signal header
        if matches >= 2:
            return i
        if matches == 1 and matched_headers & _STRONG_HEADERS:
            return i
    return None


def _map_columns(header_row: list[TextWord]) -> dict[str, float]:
    """Map column names to their x-positions."""
    columns: dict[str, float] = {}
    for word in header_row:
        for header_name, pattern in _HEADER_PATTERNS.items():
            if header_name not in columns and pattern.search(word.text.strip()):
                columns[header_name] = word.bbox.center_x
                break
    return columns


def _assign_word_to_column(
    word: TextWord,
    columns: dict[str, float],
    tolerance: float = 50.0,
) -> Optional[str]:
    """Assign a word to the nearest column header."""
    best_col = None
    best_dist = tolerance

    for col_name, col_x in columns.items():
        dist = abs(word.bbox.center_x - col_x)
        if dist < best_dist:
            best_dist = dist
            best_col = col_name

    return best_col


def _parse_length(text: str) -> float:
    """Parse a length string into feet. Handles formats like 12'-6, 12.5, 150."""
    text = text.strip().replace('"', '').replace("'", "'")

    # Format: 12'-6" or 12'-6
    m = re.match(r"(\d+)'\s*-?\s*(\d+)?", text)
    if m:
        feet = int(m.group(1))
        inches = int(m.group(2)) if m.group(2) else 0
        return feet + inches / 12.0

    # Plain number (assumed feet)
    try:
        return float(text)
    except ValueError:
        return 0.0


def extract_tables_from_page(
    geometry: PageGeometry,
    classification: PageClassification,
) -> list[ScheduleTable]:
    """Extract schedule tables from a single page."""
    if classification.page_type != PageType.SCHEDULE:
        # Also check for schedule-like content on other pages
        page_text = " ".join(w.text for w in geometry.words).upper()
        has_schedule = any(p.search(page_text) for p in _TABLE_TYPE_PATTERNS.values())
        if not has_schedule:
            return []

    words = geometry.words
    if not words:
        return []

    page_text = " ".join(w.text for w in words).upper()
    table_type = _detect_table_type(page_text)

    # Cluster words into rows
    rows = _cluster_by_y(words)
    if not rows:
        return []

    # Find header row
    header_idx = _find_header_row(rows)
    if header_idx is None:
        logger.debug("Page %d: no header row found for table extraction", geometry.page_num)
        return []

    header_row = rows[header_idx]
    columns = _map_columns(header_row)
    if len(columns) < 2:
        logger.debug("Page %d: insufficient columns mapped (%d)", geometry.page_num, len(columns))
        return []

    logger.info(
        "Page %d: found %s table with columns: %s",
        geometry.page_num, table_type, list(columns.keys()),
    )

    # Parse data rows
    schedule_rows: list[ScheduleRow] = []
    for row in rows[header_idx + 1:]:
        row_data: dict[str, str] = {}
        for word in row:
            col = _assign_word_to_column(word, columns)
            if col:
                existing = row_data.get(col, "")
                row_data[col] = (existing + " " + word.text).strip()

        if not row_data:
            continue

        # Parse into ScheduleRow
        mark = row_data.get("MARK", "").strip()
        size = row_data.get("SIZE", "").strip()

        # Skip empty rows or separator rows
        if not mark and not size:
            continue

        # Validate row is real data, not sentence fragments
        if not _is_valid_schedule_row(mark, size):
            continue

        qty_str = row_data.get("QTY", "1").strip()
        try:
            qty = int(re.sub(r"[^\d]", "", qty_str) or "1")
        except ValueError:
            qty = 1

        length_str = row_data.get("LENGTH", "0").strip()
        length_ft = _parse_length(length_str)

        weight_str = row_data.get("WEIGHT", "0").strip()
        try:
            weight_plf = float(re.sub(r"[^\d.]", "", weight_str) or "0")
        except ValueError:
            weight_plf = 0.0

        remarks = row_data.get("REMARKS", "").strip()

        schedule_rows.append(ScheduleRow(
            mark=mark,
            size=size,
            qty=qty,
            length_ft=length_ft,
            weight_plf=weight_plf,
            remarks=remarks,
        ))

    if schedule_rows:
        table = ScheduleTable(
            page_num=geometry.page_num,
            table_type=table_type,
            headers=list(columns.keys()),
            rows=schedule_rows,
        )
        logger.info(
            "Page %d: extracted %d rows from %s",
            geometry.page_num, len(schedule_rows), table_type,
        )
        return [table]

    return []


def extract_all_tables(
    geometries: list[PageGeometry],
    classifications: list[PageClassification],
    ai_helper=None,
) -> list[ScheduleTable]:
    """Extract tables from all pages."""
    all_tables: list[ScheduleTable] = []
    class_map = {c.page_num: c for c in classifications}

    for geom in geometries:
        classification = class_map.get(geom.page_num)
        if classification is None:
            continue

        # Try regex first
        tables = extract_tables_from_page(geom, classification)

        # AI fallback for schedule pages when ai_helper available
        if ai_helper and classification.page_type == PageType.SCHEDULE:
            try:
                ai_rows = ai_helper.extract_table(geom.page_num)
                if ai_rows:
                    ai_schedule_rows = _parse_ai_table_rows(ai_rows)
                    if ai_schedule_rows:
                        # AI results replace regex results
                        page_text = " ".join(w.text for w in geom.words).upper()
                        table_type = _detect_table_type(page_text)
                        tables = [ScheduleTable(
                            page_num=geom.page_num,
                            table_type=table_type,
                            headers=["MARK", "SIZE", "QTY", "LENGTH"],
                            rows=ai_schedule_rows,
                        )]
                        logger.info("Page %d: AI extracted %d schedule rows",
                                    geom.page_num, len(ai_schedule_rows))
            except Exception as e:
                logger.warning("Page %d: AI table extraction failed: %s",
                               geom.page_num, e)

        all_tables.extend(tables)

    logger.info("Extracted %d schedule tables total", len(all_tables))
    return all_tables
