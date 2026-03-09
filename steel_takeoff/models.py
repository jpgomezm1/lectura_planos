"""Shared types and dataclasses for the steel takeoff system."""

from __future__ import annotations

import enum
from dataclasses import dataclass, field
from typing import Optional


# ── Enums ──────────────────────────────────────────────────────────────────────

class PageType(enum.Enum):
    GENERAL_NOTES = "GENERAL_NOTES"
    FRAMING_PLAN = "FRAMING_PLAN"
    ELEVATION = "ELEVATION"
    SECTION_DETAIL = "SECTION_DETAIL"
    CONNECTION_DETAIL = "CONNECTION_DETAIL"
    SCHEDULE = "SCHEDULE"
    BRACE_ELEVATION = "BRACE_ELEVATION"
    UNKNOWN = "UNKNOWN"


class ShapeFamily(enum.Enum):
    W = "W"
    HSS_RECT = "HSS_RECT"
    HSS_ROUND = "HSS_ROUND"
    L = "L"
    C = "C"
    MC = "MC"
    WT = "WT"
    PL = "PL"
    PIPE = "PIPE"


class ElementCategory(enum.Enum):
    COLUMN = "COLUMN"
    BEAM = "BEAM"
    BRACE = "BRACE"
    MISC = "MISC"


# ── Geometry Primitives ────────────────────────────────────────────────────────

@dataclass
class BBox:
    x0: float
    y0: float
    x1: float
    y1: float

    @property
    def width(self) -> float:
        return abs(self.x1 - self.x0)

    @property
    def height(self) -> float:
        return abs(self.y1 - self.y0)

    @property
    def center_x(self) -> float:
        return (self.x0 + self.x1) / 2.0

    @property
    def center_y(self) -> float:
        return (self.y0 + self.y1) / 2.0


@dataclass
class TextWord:
    text: str
    bbox: BBox
    page_num: int


@dataclass
class LineSegment:
    x0: float
    y0: float
    x1: float
    y1: float
    page_num: int

    @property
    def length_px(self) -> float:
        return ((self.x1 - self.x0) ** 2 + (self.y1 - self.y0) ** 2) ** 0.5

    @property
    def angle_deg(self) -> float:
        import math
        dx = self.x1 - self.x0
        dy = self.y1 - self.y0
        return math.degrees(math.atan2(abs(dy), abs(dx)))

    @property
    def is_horizontal(self) -> bool:
        return self.angle_deg < 15

    @property
    def is_vertical(self) -> bool:
        return self.angle_deg > 75

    @property
    def is_diagonal(self) -> bool:
        angle = self.angle_deg
        return 15 <= angle <= 75

    @property
    def midpoint(self) -> tuple[float, float]:
        return ((self.x0 + self.x1) / 2.0, (self.y0 + self.y1) / 2.0)


# ── Extraction Results ─────────────────────────────────────────────────────────

@dataclass
class PageGeometry:
    page_num: int
    lines: list[LineSegment] = field(default_factory=list)
    words: list[TextWord] = field(default_factory=list)
    width: float = 0.0
    height: float = 0.0


@dataclass
class PageClassification:
    page_num: int
    page_type: PageType
    confidence: float
    sheet_id: str = ""
    title: str = ""


@dataclass
class ScaleInfo:
    page_num: int
    px_per_foot: float
    source: str = ""  # "dimension_text", "scale_notation", "ai_vision"
    confidence: float = 1.0


@dataclass
class ProfileHit:
    designation: str
    family: ShapeFamily
    bbox: BBox
    page_num: int
    weight_plf: Optional[float] = None
    camber: Optional[str] = None
    raw_text: str = ""


@dataclass
class MatchedElement:
    profile: ProfileHit
    line: Optional[LineSegment]
    category: ElementCategory
    length_ft: Optional[float] = None
    length_source: str = ""  # "dimension_text", "vector_measurement"
    grid_location: str = ""
    page_num: int = 0


# ── AISC / Quantity ────────────────────────────────────────────────────────────

@dataclass
class AISCShape:
    designation: str
    family: ShapeFamily
    weight_plf: float  # lb/ft
    depth_in: float = 0.0
    width_in: float = 0.0
    area_in2: float = 0.0
    ix: float = 0.0
    iy: float = 0.0


@dataclass
class SteelItem:
    designation: str
    family: ShapeFamily
    category: ElementCategory
    length_ft: float
    weight_plf: float
    total_lbs: float
    total_tons: float
    page_num: int = 0
    grid_location: str = ""
    count: int = 1


# ── Validation ─────────────────────────────────────────────────────────────────

@dataclass
class ValidationIssue:
    severity: str  # "WARNING", "ERROR", "INFO"
    message: str
    page_num: Optional[int] = None
    element: Optional[str] = None


# ── Pipeline Result ────────────────────────────────────────────────────────────

@dataclass
class TakeoffResult:
    items: list[SteelItem] = field(default_factory=list)
    page_classifications: list[PageClassification] = field(default_factory=list)
    scale_info: list[ScaleInfo] = field(default_factory=list)
    validation_issues: list[ValidationIssue] = field(default_factory=list)
    total_tons: float = 0.0
    total_items: int = 0
    api_calls_used: int = 0
    api_tokens_used: int = 0


# ── Schedule Table ─────────────────────────────────────────────────────────────

@dataclass
class ScheduleRow:
    mark: str = ""
    size: str = ""
    qty: int = 1
    length_ft: float = 0.0
    weight_plf: float = 0.0
    remarks: str = ""


@dataclass
class ScheduleTable:
    page_num: int
    table_type: str = ""  # "column_schedule", "connection_schedule", etc.
    headers: list[str] = field(default_factory=list)
    rows: list[ScheduleRow] = field(default_factory=list)
