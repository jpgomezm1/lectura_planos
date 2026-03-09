"""Module 5: Regex-based steel profile detection from extracted text words."""

from __future__ import annotations

import logging
import re
from typing import Optional

from ..config import ADJACENT_WORD_GAP_PX, CAMBER_PATTERN
from ..models import BBox, ProfileHit, ShapeFamily, TextWord

logger = logging.getLogger(__name__)

# ── Compiled regex patterns ────────────────────────────────────────────────────

# W-shapes: W18X35, W14X22, W24x68
_W_PATTERN = re.compile(
    r"^W(\d{1,2})[\s]*[Xx][\s]*(\d{1,3}\.?\d*)$"
)

# HSS rectangular: HSS8X4X1/4, HSS10X6X3/8
_HSS_RECT_PATTERN = re.compile(
    r"^HSS[\s]*(\d{1,2}(?:-\d/\d)?)"
    r"[\s]*[Xx][\s]*(\d{1,2}(?:-\d/\d)?)"
    r"[\s]*[Xx][\s]*(\d/\d{1,2}|\d\.\d+)$"
)

# HSS round: HSS6.625X0.250, HSS8.625X0.500
_HSS_ROUND_PATTERN = re.compile(
    r"^HSS[\s]*(\d{1,2}\.\d+)[\s]*[Xx][\s]*(0\.\d+)$"
)

# L-angles: L4X4X1/4, L6X4X3/8
_L_PATTERN = re.compile(
    r"^L[\s]*(\d{1,2}(?:-\d/\d)?)"
    r"[\s]*[Xx][\s]*(\d{1,2}(?:-\d/\d)?)"
    r"[\s]*[Xx][\s]*(\d/\d{1,2}|\d\.\d+)$"
)

# C-channels: C10X15.3, C8X11.5
_C_PATTERN = re.compile(
    r"^C(\d{1,2})[\s]*[Xx][\s]*(\d{1,3}\.?\d*)$"
)

# MC-channels: MC10X22, MC8X8.5
_MC_PATTERN = re.compile(
    r"^MC(\d{1,2})[\s]*[Xx][\s]*(\d{1,3}\.?\d*)$"
)

# WT-shapes: WT9X20, WT7X11
_WT_PATTERN = re.compile(
    r"^WT(\d{1,2}\.?\d*)[\s]*[Xx][\s]*(\d{1,3}\.?\d*)$"
)

# Plates: PL 1/2X12, PL3/8"X6
_PL_PATTERN = re.compile(
    r"^PL[\s]*(\d/\d{1,2}|\d+\.?\d*)[\s\"]*[Xx][\s]*(\d+\.?\d*).*$"
)

# Camber notation: [1.5]
_CAMBER_RE = re.compile(CAMBER_PATTERN)


def normalize_designation(raw: str) -> str:
    """Normalize a raw text string to standard AISC designation format."""
    s = raw.strip().upper()
    # Replace lowercase x with uppercase X
    s = re.sub(r"(?<=[0-9])\s*[xX]\s*(?=[0-9])", "X", s)
    # Remove double spaces
    s = re.sub(r"\s+", "", s)
    return s


def _try_match_single(text: str) -> Optional[tuple[str, ShapeFamily, Optional[float]]]:
    """Try to match a single text string against all steel patterns.

    Returns (designation, family, weight_plf) or None.
    """
    normalized = normalize_designation(text)

    # W-shape
    m = _W_PATTERN.match(normalized)
    if m:
        depth = m.group(1)
        weight = m.group(2)
        designation = f"W{depth}X{weight}"
        try:
            weight_plf = float(weight)
        except ValueError:
            weight_plf = None
        return designation, ShapeFamily.W, weight_plf

    # HSS rectangular (3 dimensions)
    m = _HSS_RECT_PATTERN.match(normalized)
    if m:
        return normalized, ShapeFamily.HSS_RECT, None

    # HSS round (2 dimensions, decimal)
    m = _HSS_ROUND_PATTERN.match(normalized)
    if m:
        return normalized, ShapeFamily.HSS_ROUND, None

    # L-angle
    m = _L_PATTERN.match(normalized)
    if m:
        return normalized, ShapeFamily.L, None

    # MC-channel (check before C to avoid false match)
    m = _MC_PATTERN.match(normalized)
    if m:
        weight = m.group(2)
        try:
            weight_plf = float(weight)
        except ValueError:
            weight_plf = None
        return normalized, ShapeFamily.MC, weight_plf

    # C-channel
    m = _C_PATTERN.match(normalized)
    if m:
        weight = m.group(2)
        try:
            weight_plf = float(weight)
        except ValueError:
            weight_plf = None
        return normalized, ShapeFamily.C, weight_plf

    # WT-shape
    m = _WT_PATTERN.match(normalized)
    if m:
        weight = m.group(2)
        try:
            weight_plf = float(weight)
        except ValueError:
            weight_plf = None
        return normalized, ShapeFamily.WT, weight_plf

    # Plate
    m = _PL_PATTERN.match(normalized)
    if m:
        return normalized, ShapeFamily.PL, None

    return None


def _is_plausible_merge(combined_text: str) -> bool:
    """Validate that a merged designation is plausible."""
    result = _try_match_single(combined_text)
    if result is None:
        return False
    designation, family, weight_plf = result
    # W-shapes: AISC max is W44X335 (335 plf). Cap at 400 to be safe.
    if family == ShapeFamily.W and weight_plf and weight_plf > 400:
        return False
    # C/MC/WT shapes also have weight_plf; cap at 400
    if family in (ShapeFamily.C, ShapeFamily.MC, ShapeFamily.WT) and weight_plf and weight_plf > 400:
        return False
    return True


def _merge_adjacent_words(words: list[TextWord]) -> list[TextWord]:
    """Merge adjacent words that might form a split designation.

    Example: 'W18' + 'X35' within 30px gap → 'W18X35'
    Only keeps merges that produce plausible steel designations.
    """
    if len(words) < 2:
        return words

    # Sort by position (left to right within similar y)
    sorted_words = sorted(words, key=lambda w: (round(w.bbox.y0, 0), w.bbox.x0))
    merged = []
    i = 0

    while i < len(sorted_words):
        current = sorted_words[i]
        # Check if current word starts a potential steel designation
        upper = current.text.strip().upper()
        starts_pattern = (
            upper.startswith("W") or upper.startswith("HSS") or
            upper.startswith("L") or upper.startswith("C") or
            upper.startswith("MC") or upper.startswith("WT") or
            upper.startswith("PL")
        )

        if starts_pattern and i + 1 < len(sorted_words):
            next_word = sorted_words[i + 1]
            # Check gap and vertical alignment
            gap_x = next_word.bbox.x0 - current.bbox.x1
            gap_y = abs(next_word.bbox.center_y - current.bbox.center_y)

            if 0 <= gap_x <= ADJACENT_WORD_GAP_PX and gap_y < 10:
                # Merge the two words
                combined_text = current.text.strip() + next_word.text.strip()
                combined_bbox = BBox(
                    x0=min(current.bbox.x0, next_word.bbox.x0),
                    y0=min(current.bbox.y0, next_word.bbox.y0),
                    x1=max(current.bbox.x1, next_word.bbox.x1),
                    y1=max(current.bbox.y1, next_word.bbox.y1),
                )

                # Try to merge a third word (e.g. HSS + 8X4 + X1/4)
                if i + 2 < len(sorted_words):
                    third = sorted_words[i + 2]
                    gap_x2 = third.bbox.x0 - combined_bbox.x1
                    gap_y2 = abs(third.bbox.center_y - combined_bbox.center_y)
                    if 0 <= gap_x2 <= ADJACENT_WORD_GAP_PX and gap_y2 < 10:
                        triple_text = combined_text + third.text.strip()
                        if _is_plausible_merge(triple_text):
                            triple_bbox = BBox(
                                x0=min(combined_bbox.x0, third.bbox.x0),
                                y0=min(combined_bbox.y0, third.bbox.y0),
                                x1=max(combined_bbox.x1, third.bbox.x1),
                                y1=max(combined_bbox.y1, third.bbox.y1),
                            )
                            merged.append(TextWord(
                                text=triple_text,
                                bbox=triple_bbox,
                                page_num=current.page_num,
                            ))
                            i += 3
                            continue

                # Validate 2-word merge
                if _is_plausible_merge(combined_text):
                    merged.append(TextWord(
                        text=combined_text,
                        bbox=combined_bbox,
                        page_num=current.page_num,
                    ))
                    i += 2
                    continue

        merged.append(current)
        i += 1

    return merged


def detect_profiles(words: list[TextWord], page_num: int) -> list[ProfileHit]:
    """Detect steel profile designations in a list of text words.

    Steps:
    1. Merge adjacent words that may form split designations
    2. Try matching each (merged) word against patterns
    3. Extract camber notation if present nearby
    """
    hits: list[ProfileHit] = []
    seen_positions: set[tuple[float, float]] = set()

    # Phase 1: try each word individually
    for word in words:
        result = _try_match_single(word.text)
        if result:
            designation, family, weight_plf = result
            pos_key = (round(word.bbox.center_x, 1), round(word.bbox.center_y, 1))
            if pos_key not in seen_positions:
                seen_positions.add(pos_key)
                hits.append(ProfileHit(
                    designation=designation,
                    family=family,
                    bbox=word.bbox,
                    page_num=page_num,
                    weight_plf=weight_plf,
                    raw_text=word.text,
                ))

    # Phase 2: merge adjacent words and try again
    merged = _merge_adjacent_words(words)
    for word in merged:
        result = _try_match_single(word.text)
        if result:
            designation, family, weight_plf = result
            pos_key = (round(word.bbox.center_x, 1), round(word.bbox.center_y, 1))
            if pos_key not in seen_positions:
                seen_positions.add(pos_key)
                hits.append(ProfileHit(
                    designation=designation,
                    family=family,
                    bbox=word.bbox,
                    page_num=page_num,
                    weight_plf=weight_plf,
                    raw_text=word.text,
                ))

    # Phase 3: extract camber for W-shapes
    for hit in hits:
        if hit.family == ShapeFamily.W:
            _extract_camber(hit, words)

    logger.info("Page %d: found %d profile hits", page_num, len(hits))
    return hits


def _extract_camber(hit: ProfileHit, words: list[TextWord]) -> None:
    """Look for camber notation [XX] near a W-shape hit."""
    for word in words:
        m = _CAMBER_RE.search(word.text)
        if m:
            # Check proximity
            dx = abs(word.bbox.center_x - hit.bbox.center_x)
            dy = abs(word.bbox.center_y - hit.bbox.center_y)
            if dx < 100 and dy < 20:
                hit.camber = m.group(1)
                break
