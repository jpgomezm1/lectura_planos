"""Shared test fixtures for the steel takeoff tests."""

import pytest
import sys
from pathlib import Path

# Ensure the package is importable
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from steel_takeoff.models import (
    AISCShape,
    BBox,
    LineSegment,
    MatchedElement,
    PageGeometry,
    ProfileHit,
    ScaleInfo,
    ShapeFamily,
    TextWord,
    ElementCategory,
)


@pytest.fixture
def sample_words():
    """Sample text words from a framing plan page."""
    return [
        TextWord(text="W18X35", bbox=BBox(x0=100, y0=200, x1=160, y1=215), page_num=0),
        TextWord(text="W14X22", bbox=BBox(x0=300, y0=200, x1=360, y1=215), page_num=0),
        TextWord(text="W24X68", bbox=BBox(x0=500, y0=400, x1=560, y1=415), page_num=0),
        TextWord(text="HSS8X4X1/4", bbox=BBox(x0=100, y0=500, x1=190, y1=515), page_num=0),
        TextWord(text="L4X4X1/4", bbox=BBox(x0=300, y0=500, x1=380, y1=515), page_num=0),
        TextWord(text="C10X15.3", bbox=BBox(x0=500, y0=500, x1=570, y1=515), page_num=0),
        TextWord(text="WT9X20", bbox=BBox(x0=100, y0=600, x1=160, y1=615), page_num=0),
        TextWord(text="NOT_STEEL", bbox=BBox(x0=700, y0=200, x1=790, y1=215), page_num=0),
        TextWord(text="FRAMING", bbox=BBox(x0=400, y0=50, x1=480, y1=65), page_num=0),
        TextWord(text="PLAN", bbox=BBox(x0=490, y0=50, x1=530, y1=65), page_num=0),
    ]


@pytest.fixture
def split_designation_words():
    """Words that form a split steel designation."""
    return [
        TextWord(text="W18", bbox=BBox(x0=100, y0=200, x1=130, y1=215), page_num=0),
        TextWord(text="X35", bbox=BBox(x0=135, y0=200, x1=160, y1=215), page_num=0),
        TextWord(text="HSS", bbox=BBox(x0=300, y0=300, x1=330, y1=315), page_num=0),
        TextWord(text="8X4X1/4", bbox=BBox(x0=335, y0=300, x1=400, y1=315), page_num=0),
    ]


@pytest.fixture
def sample_lines():
    """Sample line segments representing structural members."""
    return [
        # Horizontal beam near W18X35
        LineSegment(x0=50, y0=210, x1=250, y1=210, page_num=0),
        # Horizontal beam near W24X68
        LineSegment(x0=450, y0=410, x1=700, y1=410, page_num=0),
        # Vertical column
        LineSegment(x0=300, y0=100, x1=300, y1=400, page_num=0),
        # Diagonal brace
        LineSegment(x0=100, y0=100, x1=250, y1=350, page_num=0),
        # Short noise line (should be filtered)
        LineSegment(x0=0, y0=0, x1=2, y1=2, page_num=0),
    ]


@pytest.fixture
def sample_geometry(sample_words, sample_lines):
    """Complete page geometry fixture."""
    return PageGeometry(
        page_num=0,
        lines=sample_lines,
        words=sample_words,
        width=1200,
        height=900,
    )


@pytest.fixture
def sample_scale():
    """Sample scale info."""
    return ScaleInfo(
        page_num=0,
        px_per_foot=10.0,
        source="dimension_text",
        confidence=0.9,
    )


@pytest.fixture
def sample_aisc_db():
    """Small AISC database for testing."""
    return {
        "W18X35": AISCShape(
            designation="W18X35", family=ShapeFamily.W,
            weight_plf=35.0, depth_in=17.7, width_in=6.0, area_in2=10.3,
        ),
        "W14X22": AISCShape(
            designation="W14X22", family=ShapeFamily.W,
            weight_plf=22.0, depth_in=13.7, width_in=5.0, area_in2=6.49,
        ),
        "W24X68": AISCShape(
            designation="W24X68", family=ShapeFamily.W,
            weight_plf=68.0, depth_in=23.7, width_in=8.96, area_in2=20.1,
        ),
        "HSS8X4X1/4": AISCShape(
            designation="HSS8X4X1/4", family=ShapeFamily.HSS_RECT,
            weight_plf=19.63, depth_in=8.0, width_in=4.0, area_in2=5.37,
        ),
        "C10X15.3": AISCShape(
            designation="C10X15.3", family=ShapeFamily.C,
            weight_plf=15.3, depth_in=10.0, width_in=2.6, area_in2=4.48,
        ),
        "WT9X20": AISCShape(
            designation="WT9X20", family=ShapeFamily.WT,
            weight_plf=20.0, depth_in=8.95, width_in=6.01, area_in2=5.88,
        ),
    }


@pytest.fixture
def dimension_words():
    """Text words representing dimension annotations."""
    return [
        TextWord(text="25'-0\"", bbox=BBox(x0=140, y0=225, x1=190, y1=240), page_num=0),
        TextWord(text="30'-6\"", bbox=BBox(x0=550, y0=425, x1=600, y1=440), page_num=0),
    ]
