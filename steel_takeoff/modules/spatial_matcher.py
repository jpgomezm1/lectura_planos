"""Module 6: Match profile labels to geometry using Shapely STRtree spatial index."""

from __future__ import annotations

import logging
import math
import re
from typing import Optional

from shapely.geometry import LineString, Point
from shapely.strtree import STRtree

from ..config import (
    DIMENSION_SEARCH_RADIUS,
    HORIZONTAL_ANGLE_LIMIT,
    MATCH_DISTANCE_PX,
    VERTICAL_ANGLE_LIMIT,
)
from ..models import (
    ElementCategory,
    LineSegment,
    MatchedElement,
    PageGeometry,
    ProfileHit,
    ScaleInfo,
    TextWord,
)

logger = logging.getLogger(__name__)

# Grid label pattern: A, B, C, 1, 2, 3, A.1, etc.
_GRID_LABEL_PATTERN = re.compile(r"^[A-Z](?:\.\d)?$|^\d{1,2}(?:\.\d)?$")

# Dimension text pattern for finding annotated lengths
_DIM_TEXT_PATTERN = re.compile(r"(\d{1,3})'\s*-?\s*(\d{1,2})?\"?")


def _build_line_index(
    lines: list[LineSegment],
) -> tuple[STRtree, list[LineString], list[LineSegment]]:
    """Build a Shapely STRtree index from line segments."""
    shapely_lines: list[LineString] = []
    original_lines: list[LineSegment] = []

    for line in lines:
        if line.length_px < 10:  # Skip very short lines
            continue
        geom = LineString([(line.x0, line.y0), (line.x1, line.y1)])
        shapely_lines.append(geom)
        original_lines.append(line)

    tree = STRtree(shapely_lines) if shapely_lines else STRtree([Point(0, 0)])
    return tree, shapely_lines, original_lines


def _categorize_line(line: LineSegment) -> ElementCategory:
    """Categorize a line segment based on its angle."""
    angle = line.angle_deg
    if angle < HORIZONTAL_ANGLE_LIMIT:
        return ElementCategory.BEAM
    elif angle > VERTICAL_ANGLE_LIMIT:
        return ElementCategory.COLUMN
    else:
        return ElementCategory.BRACE


def _find_dimension_text_length(
    line: LineSegment,
    words: list[TextWord],
    search_radius: float = DIMENSION_SEARCH_RADIUS,
) -> Optional[float]:
    """Search for dimension text near a line (midpoint, endpoints, quartiles).

    Returns length in feet if found, None otherwise.
    """
    # Build list of search points along the line
    search_points = [
        line.midpoint,
        ((line.x0 + line.x1 * 3) / 4, (line.y0 + line.y1 * 3) / 4),  # 75%
        ((line.x0 * 3 + line.x1) / 4, (line.y0 * 3 + line.y1) / 4),  # 25%
        (line.x0, line.y0),  # start
        (line.x1, line.y1),  # end
    ]

    best_match = None
    best_dist = search_radius

    for sx, sy in search_points:
        for word in words:
            dx = abs(word.bbox.center_x - sx)
            dy = abs(word.bbox.center_y - sy)
            if dx > search_radius or dy > search_radius:
                continue
            m = _DIM_TEXT_PATTERN.search(word.text)
            if m:
                dist = (dx ** 2 + dy ** 2) ** 0.5
                if dist < best_dist:
                    feet = int(m.group(1))
                    inches = int(m.group(2)) if m.group(2) else 0
                    best_match = feet + inches / 12.0
                    best_dist = dist

    return best_match


def _find_grid_location(
    line: LineSegment,
    words: list[TextWord],
    search_radius: float = 200.0,
) -> str:
    """Find nearby grid labels for a line segment."""
    mid_x, mid_y = line.midpoint
    grid_labels: list[str] = []

    for word in words:
        if not _GRID_LABEL_PATTERN.match(word.text.strip()):
            continue

        dx = abs(word.bbox.center_x - mid_x)
        dy = abs(word.bbox.center_y - mid_y)

        if dx < search_radius and dy < search_radius:
            grid_labels.append(word.text.strip())

    if len(grid_labels) >= 2:
        return f"{grid_labels[0]}-{grid_labels[1]}"
    elif grid_labels:
        return grid_labels[0]
    return ""


def match_profiles_to_geometry(
    profiles: list[ProfileHit],
    geometry: PageGeometry,
    scale_info: ScaleInfo,
) -> list[MatchedElement]:
    """Match profile labels to nearest geometry lines.

    For each profile hit:
    1. Query STRtree for nearest line from text bbox center
    2. Accept if distance < MATCH_DISTANCE_PX
    3. Compute real-world length using scale
    4. Prefer dimension-text lengths over vector measurements
    5. Categorize by line angle
    6. Extract grid location
    """
    if not profiles:
        return []

    lines = geometry.lines
    words = geometry.words

    # Build spatial index
    tree, shapely_lines, original_lines = _build_line_index(lines)

    matches: list[MatchedElement] = []

    for profile in profiles:
        # Query point: center of profile text bbox
        query_point = Point(profile.bbox.center_x, profile.bbox.center_y)

        # Find nearest line
        best_line = None
        best_distance = MATCH_DISTANCE_PX

        if shapely_lines:
            nearest_idx = tree.nearest(query_point)
            if nearest_idx is not None:
                if isinstance(nearest_idx, (int,)):
                    idx = nearest_idx
                else:
                    # STRtree.nearest may return geometry; find its index
                    try:
                        idx = shapely_lines.index(nearest_idx)
                    except (ValueError, TypeError):
                        idx = None

                if idx is not None and idx < len(original_lines):
                    distance = shapely_lines[idx].distance(query_point)
                    if distance <= MATCH_DISTANCE_PX:
                        best_line = original_lines[idx]
                        best_distance = distance

        # If no match via STRtree, try brute force for nearby lines
        if best_line is None:
            for line in lines:
                if line.length_px < 20:
                    continue
                mid_x, mid_y = line.midpoint
                dist = math.sqrt(
                    (profile.bbox.center_x - mid_x) ** 2 +
                    (profile.bbox.center_y - mid_y) ** 2
                )
                if dist < best_distance:
                    best_distance = dist
                    best_line = line

        # Compute length
        length_ft = None
        length_source = ""

        if best_line:
            # Prefer dimension text length
            dim_length = _find_dimension_text_length(best_line, words)
            if dim_length and dim_length > 0:
                length_ft = dim_length
                length_source = "dimension_text"
            else:
                # Compute from vector measurement
                if scale_info.px_per_foot > 0:
                    length_ft = best_line.length_px / scale_info.px_per_foot
                    length_source = "vector_measurement"

            category = _categorize_line(best_line)
            grid_loc = _find_grid_location(best_line, words)
        else:
            category = ElementCategory.MISC
            grid_loc = ""

        matches.append(MatchedElement(
            profile=profile,
            line=best_line,
            category=category,
            length_ft=length_ft,
            length_source=length_source,
            grid_location=grid_loc,
            page_num=geometry.page_num,
        ))

    matched_count = sum(1 for m in matches if m.line is not None)
    logger.info(
        "Page %d: matched %d/%d profiles to lines",
        geometry.page_num, matched_count, len(profiles),
    )
    return matches


def match_all_pages(
    all_profiles: dict[int, list[ProfileHit]],
    geometries: list[PageGeometry],
    scales: list[ScaleInfo],
    framing_pages: set[int] | None = None,
) -> list[MatchedElement]:
    """Match profiles to geometry across all pages."""
    from .scale_calibrator import get_best_scale

    all_matches: list[MatchedElement] = []
    geom_map = {g.page_num: g for g in geometries}

    for page_num, profiles in all_profiles.items():
        geom = geom_map.get(page_num)
        if geom is None:
            continue

        scale_val = get_best_scale(scales, page_num, framing_pages=framing_pages)
        scale_info = ScaleInfo(
            page_num=page_num,
            px_per_foot=scale_val,
        )

        matches = match_profiles_to_geometry(profiles, geom, scale_info)
        all_matches.extend(matches)

    logger.info("Total matched elements: %d", len(all_matches))
    return all_matches
