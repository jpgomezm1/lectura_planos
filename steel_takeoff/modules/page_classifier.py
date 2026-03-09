"""Module 2: Classify PDF pages by type using keyword scoring and sheet IDs."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Optional

from ..config import (
    CLASSIFICATION_CONFIDENCE_THRESHOLD,
    PAGE_KEYWORDS_PATH,
    SHEET_ID_PREFIXES,
)
from ..models import PageClassification, PageGeometry, PageType, TextWord

logger = logging.getLogger(__name__)

# Sheet ID pattern: S10, S201, S40.1, etc.
_SHEET_ID_PATTERN = re.compile(r"\b(S\d{2,3}(?:\.\d)?)\b")


def _load_keywords(path: Path) -> dict:
    """Load keyword scoring dictionaries from JSON."""
    try:
        with open(path, "r") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        logger.warning("Could not load keywords from %s: %s", path, e)
        return {}


def _extract_page_text(words: list[TextWord]) -> str:
    """Concatenate all text words on a page."""
    return " ".join(w.text for w in words).upper()


def _find_sheet_id(text: str) -> Optional[str]:
    """Extract sheet ID from page text (e.g., 'S201', 'S40')."""
    matches = _SHEET_ID_PATTERN.findall(text)
    if matches:
        # Prefer the last match (usually in title block at bottom)
        return matches[-1]
    return None


def _classify_by_sheet_id(sheet_id: str) -> Optional[PageType]:
    """Map sheet ID prefix to page type."""
    if not sheet_id:
        return None
    # Try exact match first, then prefix
    prefix = sheet_id[:3]
    type_name = SHEET_ID_PREFIXES.get(prefix)
    if type_name:
        try:
            return PageType(type_name)
        except ValueError:
            pass
    # Try 2-char prefix
    prefix2 = sheet_id[:2]
    # S2x = framing, S4x = elevation, etc.
    for key, val in SHEET_ID_PREFIXES.items():
        if sheet_id.startswith(key):
            try:
                return PageType(val)
            except ValueError:
                pass
    return None


def _score_keywords(text: str, keywords_db: dict) -> list[tuple[PageType, float]]:
    """Score page text against keyword dictionaries.

    Returns sorted list of (PageType, score) pairs.
    """
    scores: list[tuple[PageType, float]] = []

    for type_name, config in keywords_db.items():
        kw_list = config.get("keywords", [])
        weight = config.get("weight", 1.0)
        score = 0.0

        for kw in kw_list:
            count = text.count(kw.upper())
            if count > 0:
                score += count * weight

        try:
            page_type = PageType(type_name)
            if score > 0:
                scores.append((page_type, score))
        except ValueError:
            pass

    scores.sort(key=lambda x: x[1], reverse=True)
    return scores


def _extract_title(words: list[TextWord]) -> str:
    """Try to extract the page title from the title block area.

    Title blocks are typically in the bottom-right or right side of the page.
    """
    if not words:
        return ""

    # Look for words in the bottom 15% of the page
    max_y = max(w.bbox.y1 for w in words) if words else 0
    min_y_title = max_y * 0.85

    title_words = [
        w for w in words
        if w.bbox.y0 >= min_y_title
    ]

    if not title_words:
        return ""

    # Look for common title patterns
    text = " ".join(w.text for w in sorted(title_words, key=lambda w: (w.bbox.y0, w.bbox.x0)))
    return text[:200]  # Limit length


def classify_page(
    geometry: PageGeometry,
    keywords_db: Optional[dict] = None,
) -> PageClassification:
    """Classify a single page by type.

    Strategy:
    1. Try sheet ID mapping (highest confidence)
    2. Score text against keyword dictionaries
    3. Return UNKNOWN if confidence is too low
    """
    if keywords_db is None:
        keywords_db = _load_keywords(PAGE_KEYWORDS_PATH)

    page_text = _extract_page_text(geometry.words)
    sheet_id = _find_sheet_id(page_text) or ""
    title = _extract_title(geometry.words)

    # Strategy 1: Sheet ID
    page_type = _classify_by_sheet_id(sheet_id)
    if page_type:
        logger.debug(
            "Page %d: classified as %s by sheet ID '%s'",
            geometry.page_num, page_type.value, sheet_id,
        )
        return PageClassification(
            page_num=geometry.page_num,
            page_type=page_type,
            confidence=0.9,
            sheet_id=sheet_id,
            title=title,
        )

    # Strategy 2: Keyword scoring
    scores = _score_keywords(page_text, keywords_db)
    if scores:
        best_type, best_score = scores[0]
        # Normalize confidence (rough heuristic)
        max_possible = 30.0  # Arbitrary cap
        confidence = min(best_score / max_possible, 1.0)

        if confidence >= CLASSIFICATION_CONFIDENCE_THRESHOLD:
            logger.debug(
                "Page %d: classified as %s by keywords (confidence=%.2f)",
                geometry.page_num, best_type.value, confidence,
            )
            return PageClassification(
                page_num=geometry.page_num,
                page_type=best_type,
                confidence=confidence,
                sheet_id=sheet_id,
                title=title,
            )

    # Fallback: UNKNOWN
    logger.debug("Page %d: classified as UNKNOWN (low confidence)", geometry.page_num)
    return PageClassification(
        page_num=geometry.page_num,
        page_type=PageType.UNKNOWN,
        confidence=0.0,
        sheet_id=sheet_id,
        title=title,
    )


def classify_all_pages(
    geometries: list[PageGeometry],
    ai_helper=None,
) -> list[PageClassification]:
    """Classify all pages in a PDF.

    Uses AI fallback for pages with confidence below threshold.
    """
    keywords_db = _load_keywords(PAGE_KEYWORDS_PATH)
    classifications: list[PageClassification] = []

    for geom in geometries:
        result = classify_page(geom, keywords_db)

        # AI fallback for low confidence
        if (
            result.confidence < CLASSIFICATION_CONFIDENCE_THRESHOLD
            and ai_helper is not None
        ):
            logger.info(
                "Page %d: low confidence (%.2f), trying AI fallback",
                geom.page_num, result.confidence,
            )
            try:
                ai_result = ai_helper.classify_page(geom.page_num)
                if ai_result:
                    result = ai_result
            except Exception as e:
                logger.warning("Page %d: AI fallback failed: %s", geom.page_num, e)

        classifications.append(result)

    # Log summary
    type_counts = {}
    for c in classifications:
        type_counts[c.page_type.value] = type_counts.get(c.page_type.value, 0) + 1
    logger.info("Page classifications: %s", type_counts)

    return classifications
