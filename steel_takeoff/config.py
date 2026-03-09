"""Constants, paths, and thresholds for the steel takeoff system."""

from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────────────────────

PROJECT_ROOT = Path(__file__).parent
DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = PROJECT_ROOT / "output"
AISC_CSV_PATH = DATA_DIR / "aisc_shapes_v16.csv"
PAGE_KEYWORDS_PATH = DATA_DIR / "page_type_keywords.json"

# ── PDF Extraction ─────────────────────────────────────────────────────────────

MIN_LINE_LENGTH_PX = 5          # Discard lines shorter than this (noise/hatching)
LINE_BUFFER_LIMIT = 100_000     # If buffer exceeds this, raise min_length
LINE_BUFFER_SCALE = 1.5         # Multiply min_length threshold by this when overflow
MAX_LINES_PER_PAGE = 50_000     # Hard cap on lines kept per page

# ── Scale Calibration ─────────────────────────────────────────────────────────

DIMENSION_SEARCH_RADIUS_PX = 20  # Max distance from dimension text to line
SCALE_OUTLIER_THRESHOLD = 0.10   # Reject scale values >10% from median
MIN_SCALE_SAMPLES = 2            # Minimum dimension matches for reliable scale
DEFAULT_PX_PER_FOOT = 12.0       # Fallback if no scale found

# ── Profile Detection ─────────────────────────────────────────────────────────

ADJACENT_WORD_GAP_PX = 30       # Max gap to merge split designations
CAMBER_PATTERN = r"\[(\d+\.?\d*)\]"  # e.g. [1.5] means 1.5" camber

# ── Spatial Matching ──────────────────────────────────────────────────────────

MATCH_DISTANCE_PX = 50           # Max distance from text center to nearest line
DIMENSION_SEARCH_RADIUS = 200    # Search radius for dimension text near line
HORIZONTAL_ANGLE_LIMIT = 15      # Degrees from horizontal to classify as beam
VERTICAL_ANGLE_LIMIT = 75        # Degrees from horizontal to classify as column

# ── Validation ─────────────────────────────────────────────────────────────────

BEAM_LENGTH_RANGE_FT = (2.0, 60.0)
COLUMN_HEIGHT_RANGE_FT = (8.0, 50.0)
W_SHAPE_WEIGHT_RANGE_PLF = (10.0, 730.0)
ZSCORE_OUTLIER_THRESHOLD = 3.0
SCALE_CONSISTENCY_THRESHOLD = 0.10
EXPECTED_TONNAGE_RANGE = (150.0, 400.0)  # For 3-story commercial building

# ── AI Helper ──────────────────────────────────────────────────────────────────

CLAUDE_MODEL = "claude-sonnet-4-20250514"
AI_MAX_CALLS_PER_RUN = 100
AI_MAX_RETRIES = 3
AI_RETRY_BASE_DELAY = 1.0       # seconds
CLASSIFICATION_CONFIDENCE_THRESHOLD = 0.4  # Below this → AI fallback
PAGE_RENDER_DPI_CLASSIFY = 72
PAGE_RENDER_DPI_VISION = 150

# ── Page Classification ────────────────────────────────────────────────────────

SHEET_ID_PREFIXES = {
    "S10": "GENERAL_NOTES",
    "S11": "GENERAL_NOTES",
    "S20": "FRAMING_PLAN",
    "S21": "FRAMING_PLAN",
    "S22": "FRAMING_PLAN",
    "S23": "FRAMING_PLAN",
    "S30": "SCHEDULE",
    "S40": "ELEVATION",
    "S41": "ELEVATION",
    "S50": "CONNECTION_DETAIL",
    "S51": "CONNECTION_DETAIL",
    "S60": "BRACE_ELEVATION",
    "S61": "BRACE_ELEVATION",
    "S70": "SECTION_DETAIL",
}

# ── Steel Density ──────────────────────────────────────────────────────────────

STEEL_DENSITY_PCF = 490.0       # lb/ft³
STEEL_DENSITY_PCI = STEEL_DENSITY_PCF / 1728.0  # lb/in³

# ── Excel Output ───────────────────────────────────────────────────────────────

EXCEL_SHEETS = ["Beams", "Columns", "ColdFormed", "Plates", "Summary"]
