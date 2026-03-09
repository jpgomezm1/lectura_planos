"""Module 4: Compute pixel-to-feet scale from dimension strings and geometry."""

from __future__ import annotations

import logging
import math
import re
from typing import Optional

import numpy as np

from ..config import (
    DEFAULT_PX_PER_FOOT,
    DIMENSION_SEARCH_RADIUS_PX,
    MIN_SCALE_SAMPLES,
    SCALE_OUTLIER_THRESHOLD,
)
from ..models import LineSegment, PageGeometry, ScaleInfo, TextWord

logger = logging.getLogger(__name__)

# Dimension patterns
# Format: 25'-6", 12'-0", 8', etc.
_DIM_FEET_INCHES = re.compile(r"(\d{1,3})'\s*-?\s*(\d{1,2})(?:\"|\s|$)")
_DIM_FEET_ONLY = re.compile(r"(\d{1,3})'\s*-?\s*0*\"?$")
# Format: 25'-6 (no quote)
_DIM_FEET_INCHES_NOQUOTE = re.compile(r"(\d{1,3})'\s*-\s*(\d{1,2})\b")

# Scale notation: "SCALE: 1/8" = 1'-0"", "1/4" = 1'-0""
_SCALE_NOTATION = re.compile(
    r"(?:SCALE\s*[:=]\s*)?(\d)/(\d{1,2})\s*\"?\s*=\s*1'\s*-?\s*0*\"?",
    re.IGNORECASE,
)

# Architectural scale factors (inches on paper = 1 foot real)
_ARCH_SCALES = {
    (1, 8): 1.0 / 8.0,    # 1/8" = 1'-0"
    (3, 16): 3.0 / 16.0,  # 3/16" = 1'-0"
    (1, 4): 1.0 / 4.0,    # 1/4" = 1'-0"
    (3, 8): 3.0 / 8.0,    # 3/8" = 1'-0"
    (1, 2): 1.0 / 2.0,    # 1/2" = 1'-0"
    (3, 4): 3.0 / 4.0,    # 3/4" = 1'-0"
    (1, 1): 1.0,           # 1" = 1'-0"
    (1, 16): 1.0 / 16.0,  # 1/16" = 1'-0"
}


def _parse_dimension_inches(text: str) -> Optional[float]:
    """Parse a dimension string into total inches.

    Handles: 25'-6", 12'-0", 8', 25'-6
    """
    text = text.strip()

    # Try feet + inches
    m = _DIM_FEET_INCHES.search(text)
    if m:
        feet = int(m.group(1))
        inches = int(m.group(2))
        return feet * 12 + inches

    m = _DIM_FEET_INCHES_NOQUOTE.search(text)
    if m:
        feet = int(m.group(1))
        inches = int(m.group(2))
        return feet * 12 + inches

    # Try feet only
    m = _DIM_FEET_ONLY.search(text)
    if m:
        feet = int(m.group(1))
        return feet * 12

    # Simple feet with apostrophe
    m = re.match(r"^(\d{1,3})'$", text)
    if m:
        return int(m.group(1)) * 12

    return None


def _find_nearest_line(
    point_x: float,
    point_y: float,
    lines: list[LineSegment],
    max_distance: float,
    prefer_orientation: Optional[str] = None,  # "horizontal" or "vertical"
) -> Optional[LineSegment]:
    """Find the nearest structural line to a point within max_distance."""
    best_line = None
    best_dist = max_distance

    for line in lines:
        # Skip very short lines (likely not structural)
        if line.length_px < 30:
            continue

        # Filter by orientation if specified
        if prefer_orientation == "horizontal" and not line.is_horizontal:
            continue
        if prefer_orientation == "vertical" and not line.is_vertical:
            continue

        # Distance from point to line midpoint
        mid_x, mid_y = line.midpoint
        dist = math.sqrt((point_x - mid_x) ** 2 + (point_y - mid_y) ** 2)

        # Also check distance to line endpoints
        dist_p1 = math.sqrt((point_x - line.x0) ** 2 + (point_y - line.y0) ** 2)
        dist_p2 = math.sqrt((point_x - line.x1) ** 2 + (point_y - line.y1) ** 2)
        min_dist = min(dist, dist_p1, dist_p2)

        if min_dist < best_dist:
            best_dist = min_dist
            best_line = line

    return best_line


def _parse_scale_notation(words: list[TextWord]) -> Optional[float]:
    """Try to find scale notation in text (e.g., 'SCALE: 1/8" = 1'-0"').

    Returns px_per_foot if found, None otherwise.
    """
    full_text = " ".join(w.text for w in words)
    m = _SCALE_NOTATION.search(full_text)
    if m:
        num = int(m.group(1))
        den = int(m.group(2))
        scale_key = (num, den)
        if scale_key in _ARCH_SCALES:
            # inches_on_paper per foot_real
            inches_per_foot = _ARCH_SCALES[scale_key]
            # At 72 DPI, 1 inch = 72 pixels
            # But PDF coordinates are in points (1 point = 1/72 inch)
            # So 1 inch on paper = 72 points in PDF
            px_per_foot = inches_per_foot * 72.0
            logger.info(
                "Found scale notation: %d/%d\" = 1'-0\" → %.2f px/ft",
                num, den, px_per_foot,
            )
            return px_per_foot
    return None


def calibrate_page_scale(geometry: PageGeometry) -> Optional[ScaleInfo]:
    """Compute the scale for a single page.

    Strategy:
    1. Find dimension text strings (e.g., "25'-6"")
    2. Match each to nearest horizontal/vertical line
    3. Compute scale from each pair
    4. Take median, reject outliers
    5. Fallback: parse scale notation
    """
    words = geometry.words
    lines = geometry.lines
    page_num = geometry.page_num

    if not words or not lines:
        return None

    # ── Strategy 1: Dimension text matching ─────────────────────────────────
    scale_samples: list[float] = []

    for word in words:
        real_inches = _parse_dimension_inches(word.text)
        if real_inches is None or real_inches < 12:  # Skip very short dims
            continue

        # Determine orientation of dimension
        # Horizontal dims are usually near horizontal lines
        # Vertical dims near vertical lines
        nearest = _find_nearest_line(
            word.bbox.center_x,
            word.bbox.center_y,
            lines,
            max_distance=DIMENSION_SEARCH_RADIUS_PX * 5,
        )

        if nearest and nearest.length_px > 20:
            scale = nearest.length_px / real_inches
            px_per_foot = scale * 12.0

            # Sanity: px_per_foot should be reasonable (2-100 for architectural drawings)
            if 2.0 < px_per_foot < 200.0:
                scale_samples.append(px_per_foot)

    # ── Consensus from dimension matches ────────────────────────────────────
    if len(scale_samples) >= MIN_SCALE_SAMPLES:
        median_scale = float(np.median(scale_samples))

        # Reject outliers
        filtered = [
            s for s in scale_samples
            if abs(s - median_scale) / median_scale <= SCALE_OUTLIER_THRESHOLD
        ]

        if filtered:
            final_scale = float(np.median(filtered))
            logger.info(
                "Page %d: scale from %d dimension matches (median=%.2f px/ft, "
                "%d/%d samples after outlier rejection)",
                page_num, len(scale_samples), final_scale,
                len(filtered), len(scale_samples),
            )
            return ScaleInfo(
                page_num=page_num,
                px_per_foot=final_scale,
                source="dimension_text",
                confidence=min(len(filtered) / 5.0, 1.0),
            )

    # ── Strategy 2: Scale notation ──────────────────────────────────────────
    notation_scale = _parse_scale_notation(words)
    if notation_scale:
        return ScaleInfo(
            page_num=page_num,
            px_per_foot=notation_scale,
            source="scale_notation",
            confidence=0.8,
        )

    # ── Strategy 3: Single dimension match (lower confidence) ───────────────
    if len(scale_samples) == 1:
        logger.info(
            "Page %d: scale from single dimension match (%.2f px/ft)",
            page_num, scale_samples[0],
        )
        return ScaleInfo(
            page_num=page_num,
            px_per_foot=scale_samples[0],
            source="dimension_text",
            confidence=0.4,
        )

    return None


def calibrate_all_pages(
    geometries: list[PageGeometry],
    page_types: Optional[dict[int, str]] = None,
) -> list[ScaleInfo]:
    """Calibrate scale for all pages. Prefer framing plan pages."""
    scales: list[ScaleInfo] = []

    # Process framing plans first for best scale data
    framing_pages = []
    other_pages = []

    for geom in geometries:
        if page_types and page_types.get(geom.page_num) == "FRAMING_PLAN":
            framing_pages.append(geom)
        else:
            other_pages.append(geom)

    # Calibrate framing plans first
    for geom in framing_pages + other_pages:
        scale = calibrate_page_scale(geom)
        if scale:
            scales.append(scale)

    # If we have framing plan scales, use their median as reference
    framing_scales = [s for s in scales if s.source == "dimension_text" and s.confidence > 0.5]
    if framing_scales:
        ref_scale = float(np.median([s.px_per_foot for s in framing_scales]))
        logger.info("Reference scale from framing plans: %.2f px/ft", ref_scale)

    logger.info("Calibrated scale for %d/%d pages", len(scales), len(geometries))
    return scales


def get_best_scale(
    scales: list[ScaleInfo],
    page_num: int,
    framing_pages: Optional[set[int]] = None,
) -> float:
    """Get the best scale for a given page.

    Uses framing plan reference scale to reject wildly off page scales.
    Priority: validated page-specific > framing reference > high-conf median > default.
    """
    # Compute framing reference scale
    framing_scales = [s for s in scales if framing_pages and s.page_num in framing_pages]
    if framing_scales:
        ref = float(np.median([s.px_per_foot for s in framing_scales]))
    else:
        high_conf = [s for s in scales if s.confidence > 0.5]
        if high_conf:
            ref = float(np.median([s.px_per_foot for s in high_conf]))
        elif scales:
            ref = float(np.median([s.px_per_foot for s in scales]))
        else:
            return DEFAULT_PX_PER_FOOT

    # Page-specific: accept only if within 25% of reference
    for s in scales:
        if s.page_num == page_num:
            if ref > 0 and abs(s.px_per_foot - ref) / ref <= 0.25:
                return s.px_per_foot
            break  # page has a scale but it's too far off

    return ref
