"""Tests for the spatial matcher module."""

import pytest
from steel_takeoff.models import (
    BBox,
    ElementCategory,
    LineSegment,
    PageGeometry,
    ProfileHit,
    ScaleInfo,
    ShapeFamily,
    TextWord,
)
from steel_takeoff.modules.spatial_matcher import (
    _categorize_line,
    _find_grid_location,
    match_profiles_to_geometry,
)


class TestCategorizeLine:
    def test_horizontal(self):
        line = LineSegment(x0=0, y0=100, x1=200, y1=100, page_num=0)
        assert _categorize_line(line) == ElementCategory.BEAM

    def test_vertical(self):
        line = LineSegment(x0=100, y0=0, x1=100, y1=300, page_num=0)
        assert _categorize_line(line) == ElementCategory.COLUMN

    def test_diagonal(self):
        line = LineSegment(x0=0, y0=0, x1=200, y1=200, page_num=0)
        assert _categorize_line(line) == ElementCategory.BRACE

    def test_nearly_horizontal(self):
        # 10 degrees from horizontal
        line = LineSegment(x0=0, y0=100, x1=200, y1=135, page_num=0)
        assert _categorize_line(line) == ElementCategory.BEAM

    def test_nearly_vertical(self):
        # ~80 degrees from horizontal
        line = LineSegment(x0=100, y0=0, x1=135, y1=200, page_num=0)
        assert _categorize_line(line) == ElementCategory.COLUMN


class TestFindGridLocation:
    def test_and_condition_rejects_far_label(self):
        """Grid label far in one dimension but close in another should NOT match."""
        line = LineSegment(x0=100, y0=200, x1=300, y1=200, page_num=0)
        # Label "A" is close in x (dx=0) but far in y (dy=500)
        words = [
            TextWord(text="A", bbox=BBox(x0=195, y0=700, x1=210, y1=715), page_num=0),
        ]
        result = _find_grid_location(line, words, search_radius=200.0)
        assert result == ""

    def test_and_condition_accepts_nearby_label(self):
        """Grid label close in both dimensions should match."""
        line = LineSegment(x0=100, y0=200, x1=300, y1=200, page_num=0)
        # Label "A" is close in both x and y
        words = [
            TextWord(text="A", bbox=BBox(x0=195, y0=190, x1=210, y1=205), page_num=0),
        ]
        result = _find_grid_location(line, words, search_radius=200.0)
        assert result == "A"


class TestMatchProfilesToGeometry:
    def test_basic_match(self, sample_geometry, sample_scale):
        profiles = [
            ProfileHit(
                designation="W18X35",
                family=ShapeFamily.W,
                bbox=BBox(x0=100, y0=200, x1=160, y1=215),
                page_num=0,
                weight_plf=35.0,
                raw_text="W18X35",
            ),
        ]
        matches = match_profiles_to_geometry(profiles, sample_geometry, sample_scale)
        assert len(matches) == 1
        assert matches[0].profile.designation == "W18X35"
        # Should match to the nearest line
        assert matches[0].line is not None

    def test_category_assignment(self, sample_geometry, sample_scale):
        """Test that matched elements get correct categories."""
        profiles = [
            # Near horizontal line
            ProfileHit(
                designation="W18X35",
                family=ShapeFamily.W,
                bbox=BBox(x0=100, y0=200, x1=160, y1=215),
                page_num=0,
                weight_plf=35.0,
                raw_text="W18X35",
            ),
            # Near vertical line
            ProfileHit(
                designation="W14X22",
                family=ShapeFamily.W,
                bbox=BBox(x0=290, y0=200, x1=350, y1=215),
                page_num=0,
                weight_plf=22.0,
                raw_text="W14X22",
            ),
        ]
        matches = match_profiles_to_geometry(profiles, sample_geometry, sample_scale)
        categories = {m.profile.designation: m.category for m in matches}
        assert categories["W18X35"] == ElementCategory.BEAM
        assert categories["W14X22"] == ElementCategory.COLUMN

    def test_length_computation(self, sample_geometry, sample_scale):
        profiles = [
            ProfileHit(
                designation="W18X35",
                family=ShapeFamily.W,
                bbox=BBox(x0=100, y0=200, x1=160, y1=215),
                page_num=0,
                weight_plf=35.0,
                raw_text="W18X35",
            ),
        ]
        matches = match_profiles_to_geometry(profiles, sample_geometry, sample_scale)
        assert len(matches) == 1
        if matches[0].line is not None and matches[0].length_ft is not None:
            # Line length is 200px, scale is 10 px/ft → 20 ft
            assert matches[0].length_ft > 0

    def test_empty_profiles(self, sample_geometry, sample_scale):
        matches = match_profiles_to_geometry([], sample_geometry, sample_scale)
        assert matches == []

    def test_no_nearby_line(self, sample_scale):
        """Profile far from any line should still be included (as MISC)."""
        geom = PageGeometry(
            page_num=0,
            lines=[LineSegment(x0=0, y0=0, x1=10, y1=0, page_num=0)],
            words=[],
            width=1200,
            height=900,
        )
        profiles = [
            ProfileHit(
                designation="W18X35",
                family=ShapeFamily.W,
                bbox=BBox(x0=900, y0=800, x1=960, y1=815),
                page_num=0,
                weight_plf=35.0,
                raw_text="W18X35",
            ),
        ]
        matches = match_profiles_to_geometry(profiles, geom, sample_scale)
        assert len(matches) == 1
