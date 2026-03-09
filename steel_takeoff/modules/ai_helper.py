"""Module 9: Claude API fallback helper for classification, extraction, and validation."""

from __future__ import annotations

import base64
import logging
import os
import re
import time
from pathlib import Path
from typing import Optional

import fitz  # PyMuPDF

from ..config import (
    AI_MAX_CALLS_PER_RUN,
    AI_MAX_RETRIES,
    AI_RETRY_BASE_DELAY,
    CLAUDE_MODEL,
    PAGE_RENDER_DPI_CLASSIFY,
    PAGE_RENDER_DPI_VISION,
)
from ..models import PageClassification, PageType

logger = logging.getLogger(__name__)


class AIHelper:
    """Claude API helper for fallback tasks.

    Provides AI-assisted classification, table extraction, element validation,
    and ambiguity resolution using Anthropic's Claude API.
    """

    def __init__(self, api_key: Optional[str] = None, pdf_path: Optional[str] = None):
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY", "")
        self.pdf_path = pdf_path
        self.call_count = 0
        self.token_count = 0
        self._client = None
        self._doc = None

    @property
    def client(self):
        """Lazy-init Anthropic client."""
        if self._client is None:
            if not self.api_key:
                raise RuntimeError(
                    "ANTHROPIC_API_KEY not set. Provide it via .env or environment variable."
                )
            try:
                import anthropic
                self._client = anthropic.Anthropic(api_key=self.api_key)
            except ImportError:
                raise RuntimeError("anthropic package not installed. Run: pip install anthropic")
        return self._client

    @property
    def doc(self):
        """Lazy-init PDF document."""
        if self._doc is None and self.pdf_path:
            self._doc = fitz.open(self.pdf_path)
        return self._doc

    def _check_budget(self) -> bool:
        """Check if we're within API call budget."""
        if self.call_count >= AI_MAX_CALLS_PER_RUN:
            logger.warning(
                "AI call budget exhausted (%d/%d calls used)",
                self.call_count, AI_MAX_CALLS_PER_RUN,
            )
            return False
        return True

    def _render_page(self, page_num: int, dpi: int = PAGE_RENDER_DPI_VISION) -> Optional[str]:
        """Render a PDF page to base64-encoded PNG."""
        doc = self.doc
        if doc is None:
            return None

        try:
            page = doc[page_num]
            mat = fitz.Matrix(dpi / 72.0, dpi / 72.0)
            pix = page.get_pixmap(matrix=mat)
            img_bytes = pix.tobytes("png")
            return base64.b64encode(img_bytes).decode("utf-8")
        except Exception as e:
            logger.error("Failed to render page %d: %s", page_num, e)
            return None

    def _call_api(
        self,
        messages: list[dict],
        system: str = "",
        max_tokens: int = 1024,
    ) -> Optional[str]:
        """Make an API call with retry logic."""
        if not self._check_budget():
            return None

        for attempt in range(AI_MAX_RETRIES):
            try:
                kwargs = {
                    "model": CLAUDE_MODEL,
                    "max_tokens": max_tokens,
                    "messages": messages,
                }
                if system:
                    kwargs["system"] = system

                response = self.client.messages.create(**kwargs)
                self.call_count += 1

                # Track tokens
                if hasattr(response, "usage"):
                    self.token_count += (
                        response.usage.input_tokens + response.usage.output_tokens
                    )

                # Extract text
                text_parts = []
                for block in response.content:
                    if hasattr(block, "text"):
                        text_parts.append(block.text)
                return "\n".join(text_parts)

            except Exception as e:
                delay = AI_RETRY_BASE_DELAY * (2 ** attempt)
                logger.warning(
                    "API call attempt %d failed: %s. Retrying in %.1fs",
                    attempt + 1, e, delay,
                )
                time.sleep(delay)

        logger.error("API call failed after %d retries", AI_MAX_RETRIES)
        return None

    def detect_floor_count(self, page_num: int) -> Optional[int]:
        """Detect number of building floors/stories from a page using AI vision."""
        img_b64 = self._render_page(page_num, dpi=PAGE_RENDER_DPI_CLASSIFY)
        if not img_b64:
            return None

        messages = [{
            "role": "user",
            "content": [
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": "image/png",
                        "data": img_b64,
                    },
                },
                {
                    "type": "text",
                    "text": (
                        "This is a structural engineering drawing. "
                        "How many stories/floors does this building have? "
                        "Look for clues like: number of levels shown in elevations, "
                        "general notes mentioning stories, floor labels (2ND FLOOR, 3RD FLOOR, ROOF), "
                        "or framing plan titles.\n\n"
                        "Respond with ONLY a single integer (e.g. 3). "
                        "If you cannot determine the floor count, respond with 1."
                    ),
                },
            ],
        }]

        result = self._call_api(messages, max_tokens=50)
        if not result:
            return None
        try:
            return max(1, int(re.sub(r"[^\d]", "", result.strip()) or "1"))
        except ValueError:
            return None

    def classify_page(self, page_num: int) -> Optional[PageClassification]:
        """Classify a page using AI vision."""
        img_b64 = self._render_page(page_num, dpi=PAGE_RENDER_DPI_CLASSIFY)
        if not img_b64:
            return None

        messages = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/png",
                            "data": img_b64,
                        },
                    },
                    {
                        "type": "text",
                        "text": (
                            "Classify this structural engineering drawing page. "
                            "Respond with exactly ONE of these types:\n"
                            "GENERAL_NOTES, FRAMING_PLAN, ELEVATION, SECTION_DETAIL, "
                            "CONNECTION_DETAIL, SCHEDULE, BRACE_ELEVATION, UNKNOWN\n\n"
                            "Also provide a brief title for the page.\n"
                            "Format: TYPE|title"
                        ),
                    },
                ],
            }
        ]

        result = self._call_api(messages, max_tokens=100)
        if not result:
            return None

        try:
            parts = result.strip().split("|", 1)
            type_str = parts[0].strip().upper()
            title = parts[1].strip() if len(parts) > 1 else ""
            page_type = PageType(type_str)
            return PageClassification(
                page_num=page_num,
                page_type=page_type,
                confidence=0.7,
                title=title,
            )
        except (ValueError, IndexError):
            logger.warning("Could not parse AI classification: %s", result)
            return None

    def extract_table(self, page_num: int) -> Optional[list[dict]]:
        """Extract table data from a page using AI vision."""
        img_b64 = self._render_page(page_num, dpi=PAGE_RENDER_DPI_VISION)
        if not img_b64:
            return None

        messages = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/png",
                            "data": img_b64,
                        },
                    },
                    {
                        "type": "text",
                        "text": (
                            "Extract all schedule/table data from this structural drawing. "
                            "For each row, provide: MARK, SIZE, QTY, LENGTH, WEIGHT, REMARKS. "
                            "Format each row as: MARK|SIZE|QTY|LENGTH|WEIGHT|REMARKS\n"
                            "Use '-' for missing values. One row per line."
                        ),
                    },
                ],
            }
        ]

        result = self._call_api(messages, max_tokens=2000)
        if not result:
            return None

        rows = []
        for line in result.strip().split("\n"):
            line = line.strip()
            if not line or line.startswith("#") or line.startswith("MARK"):
                continue
            parts = line.split("|")
            if len(parts) >= 2:
                rows.append({
                    "mark": parts[0].strip() if len(parts) > 0 else "",
                    "size": parts[1].strip() if len(parts) > 1 else "",
                    "qty": parts[2].strip() if len(parts) > 2 else "1",
                    "length": parts[3].strip() if len(parts) > 3 else "0",
                    "weight": parts[4].strip() if len(parts) > 4 else "0",
                    "remarks": parts[5].strip() if len(parts) > 5 else "",
                })
        return rows if rows else None

    def validate_element(
        self, designation: str, length_ft: float, category: str,
    ) -> Optional[str]:
        """Validate a single element using AI."""
        messages = [
            {
                "role": "user",
                "content": (
                    f"Is this structural steel element reasonable?\n"
                    f"Designation: {designation}\n"
                    f"Length: {length_ft:.1f} ft\n"
                    f"Category: {category}\n\n"
                    f"Respond with OK or ISSUE: <description>"
                ),
            }
        ]
        return self._call_api(messages, max_tokens=200)

    def resolve_ambiguity(self, context: str) -> Optional[str]:
        """Ask AI to resolve an ambiguous designation or measurement."""
        messages = [
            {
                "role": "user",
                "content": context,
            }
        ]
        return self._call_api(
            messages,
            system="You are a structural steel takeoff expert.",
            max_tokens=500,
        )

    def close(self) -> None:
        """Clean up resources."""
        if self._doc:
            self._doc.close()
            self._doc = None

    def get_stats(self) -> dict:
        """Return usage statistics."""
        return {
            "api_calls": self.call_count,
            "tokens_used": self.token_count,
            "budget_remaining": AI_MAX_CALLS_PER_RUN - self.call_count,
        }
