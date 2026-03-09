"""Module 3: Extract vector geometry and text from PDF pages with streaming.

Performance-critical: handles pages with up to 450K vector elements by using
streaming callbacks and progressive filtering.
"""

from __future__ import annotations

import logging
from typing import Optional

import fitz  # PyMuPDF

from ..config import (
    LINE_BUFFER_LIMIT,
    LINE_BUFFER_SCALE,
    MAX_LINES_PER_PAGE,
    MIN_LINE_LENGTH_PX,
)
from ..models import BBox, LineSegment, PageGeometry, TextWord

logger = logging.getLogger(__name__)


def extract_page_geometry(
    page: fitz.Page,
    page_num: int,
    min_line_length: float = MIN_LINE_LENGTH_PX,
) -> PageGeometry:
    """Extract lines and text words from a single PDF page.

    Uses get_cdrawings() for vector extraction with progressive filtering
    to manage memory on dense pages.
    """
    width = page.rect.width
    height = page.rect.height

    # ── Extract lines with streaming-like approach ──────────────────────────
    lines = _extract_lines_streaming(page, page_num, min_line_length)

    # ── Extract text words ──────────────────────────────────────────────────
    words = _extract_text_words(page, page_num)

    geometry = PageGeometry(
        page_num=page_num,
        lines=lines,
        words=words,
        width=width,
        height=height,
    )
    logger.info(
        "Page %d: %d lines, %d words (page size: %.0fx%.0f)",
        page_num, len(lines), len(words), width, height,
    )
    return geometry


def _extract_lines_streaming(
    page: fitz.Page,
    page_num: int,
    min_length: float,
) -> list[LineSegment]:
    """Extract line segments from page vector drawings.

    Progressive filtering: if the buffer exceeds LINE_BUFFER_LIMIT,
    raise the minimum length threshold to reduce noise.
    """
    lines: list[LineSegment] = []
    current_min_length = min_length
    raw_count = 0

    try:
        drawings = page.get_cdrawings()
    except Exception as e:
        logger.warning("Page %d: get_cdrawings() failed: %s", page_num, e)
        # Fallback to get_drawings
        try:
            drawings = page.get_drawings()
        except Exception as e2:
            logger.error("Page %d: get_drawings() also failed: %s", page_num, e2)
            return lines

    for path in drawings:
        items = path.get("items", [])
        for item in items:
            if not item:
                continue
            kind = item[0]

            # Only keep lines ('l'), skip curves, rectangles, etc.
            if kind == "l":
                raw_count += 1
                p1 = item[1]
                p2 = item[2]
                # Handle both fitz.Point objects and plain tuples
                if hasattr(p1, 'x'):
                    x0, y0 = float(p1.x), float(p1.y)
                    x1, y1 = float(p2.x), float(p2.y)
                else:
                    x0, y0 = float(p1[0]), float(p1[1])
                    x1, y1 = float(p2[0]), float(p2[1])

                # Compute length and filter
                length = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
                if length < current_min_length:
                    continue

                lines.append(LineSegment(
                    x0=x0, y0=y0, x1=x1, y1=y1,
                    page_num=page_num,
                ))

                # Progressive filtering: raise threshold if buffer too large
                if len(lines) > LINE_BUFFER_LIMIT:
                    current_min_length *= LINE_BUFFER_SCALE
                    logger.info(
                        "Page %d: buffer overflow at %d lines, raising min_length to %.1f",
                        page_num, len(lines), current_min_length,
                    )
                    # Re-filter existing lines
                    lines = [l for l in lines if l.length_px >= current_min_length]

            elif kind == "re":
                # Rectangle: extract the 4 edges as lines
                raw_count += 1
                rect = item[1]  # fitz.Rect or tuple
                if hasattr(rect, 'x0'):
                    rx0, ry0 = float(rect.x0), float(rect.y0)
                    rx1, ry1 = float(rect.x1), float(rect.y1)
                elif isinstance(rect, (tuple, list)) and len(rect) >= 4:
                    rx0, ry0 = float(rect[0]), float(rect[1])
                    rx1, ry1 = float(rect[2]), float(rect[3])
                else:
                    continue
                edges = [
                    (rx0, ry0, rx1, ry0),  # top
                    (rx1, ry0, rx1, ry1),  # right
                    (rx1, ry1, rx0, ry1),  # bottom
                    (rx0, ry1, rx0, ry0),  # left
                ]
                for ex0, ey0, ex1, ey1 in edges:
                    length = ((ex1 - ex0) ** 2 + (ey1 - ey0) ** 2) ** 0.5
                    if length >= current_min_length:
                        lines.append(LineSegment(
                            x0=ex0, y0=ey0, x1=ex1, y1=ey1,
                            page_num=page_num,
                        ))

    # Hard cap
    if len(lines) > MAX_LINES_PER_PAGE:
        # Sort by length descending, keep the longest
        lines.sort(key=lambda l: l.length_px, reverse=True)
        lines = lines[:MAX_LINES_PER_PAGE]
        logger.warning(
            "Page %d: hard-capped at %d lines (had %d)",
            page_num, MAX_LINES_PER_PAGE, len(lines),
        )

    logger.debug(
        "Page %d: %d raw elements → %d lines (min_length=%.1f)",
        page_num, raw_count, len(lines), current_min_length,
    )
    return lines


def _extract_text_words(page: fitz.Page, page_num: int) -> list[TextWord]:
    """Extract text words with bounding boxes from a page."""
    words: list[TextWord] = []

    try:
        raw_words = page.get_text("words")
    except Exception as e:
        logger.warning("Page %d: get_text('words') failed: %s", page_num, e)
        return words

    for w in raw_words:
        # w = (x0, y0, x1, y1, "text", block_no, line_no, word_no)
        if len(w) < 5:
            continue
        text = str(w[4]).strip()
        if not text:
            continue
        words.append(TextWord(
            text=text,
            bbox=BBox(x0=float(w[0]), y0=float(w[1]), x1=float(w[2]), y1=float(w[3])),
            page_num=page_num,
        ))

    return words


def extract_all_pages(pdf_path: str) -> list[PageGeometry]:
    """Extract geometry from all pages in a PDF."""
    geometries: list[PageGeometry] = []

    doc = fitz.open(pdf_path)
    try:
        for page_num in range(len(doc)):
            page = doc[page_num]
            geom = extract_page_geometry(page, page_num)
            geometries.append(geom)
    finally:
        doc.close()

    logger.info("Extracted geometry from %d pages", len(geometries))
    return geometries
