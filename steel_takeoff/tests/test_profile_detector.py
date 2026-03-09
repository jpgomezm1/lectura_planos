"""Tests for the profile detector module."""

import pytest
from steel_takeoff.models import BBox, ShapeFamily, TextWord
from steel_takeoff.modules.profile_detector import (
    detect_profiles,
    normalize_designation,
    _try_match_single,
    _merge_adjacent_words,
    _is_plausible_merge,
)


class TestNormalizeDesignation:
    def test_w_shape(self):
        assert normalize_designation("W18x35") == "W18X35"
        assert normalize_designation("w18 X 35") == "W18X35"
        assert normalize_designation("  W18X35  ") == "W18X35"

    def test_hss(self):
        assert normalize_designation("HSS8x4x1/4") == "HSS8X4X1/4"
        assert normalize_designation("hss 8 x 4 x 1/4") == "HSS8X4X1/4"

    def test_angle(self):
        assert normalize_designation("L4x4x1/4") == "L4X4X1/4"

    def test_channel(self):
        assert normalize_designation("C10x15.3") == "C10X15.3"


class TestTryMatchSingle:
    def test_w_shape(self):
        result = _try_match_single("W18X35")
        assert result is not None
        designation, family, weight = result
        assert designation == "W18X35"
        assert family == ShapeFamily.W
        assert weight == 35.0

    def test_w_shape_decimal(self):
        result = _try_match_single("W6X8.5")
        assert result is not None
        assert result[0] == "W6X8.5"
        assert result[2] == 8.5

    def test_hss_rect(self):
        result = _try_match_single("HSS8X4X1/4")
        assert result is not None
        assert result[1] == ShapeFamily.HSS_RECT

    def test_hss_round(self):
        result = _try_match_single("HSS6.625X0.250")
        assert result is not None
        assert result[1] == ShapeFamily.HSS_ROUND

    def test_angle(self):
        result = _try_match_single("L4X4X1/4")
        assert result is not None
        assert result[1] == ShapeFamily.L

    def test_channel(self):
        result = _try_match_single("C10X15.3")
        assert result is not None
        assert result[1] == ShapeFamily.C
        assert result[2] == 15.3

    def test_mc_channel(self):
        result = _try_match_single("MC10X22")
        assert result is not None
        assert result[1] == ShapeFamily.MC

    def test_wt(self):
        result = _try_match_single("WT9X20")
        assert result is not None
        assert result[1] == ShapeFamily.WT
        assert result[2] == 20.0

    def test_plate(self):
        result = _try_match_single("PL1/2X12")
        assert result is not None
        assert result[1] == ShapeFamily.PL

    def test_non_steel(self):
        assert _try_match_single("FRAMING") is None
        assert _try_match_single("PLAN") is None
        assert _try_match_single("123") is None
        assert _try_match_single("A1") is None

    def test_lowercase_x(self):
        result = _try_match_single("W18x35")
        assert result is not None
        assert result[0] == "W18X35"


class TestIsPlausibleMerge:
    def test_valid_w_shape(self):
        assert _is_plausible_merge("W18X35") is True

    def test_valid_hss(self):
        assert _is_plausible_merge("HSS8X4X1/4") is True

    def test_implausible_w_shape_high_weight(self):
        """W24X5520 should NOT be plausible — weight_plf=5520 is way over AISC max."""
        assert _is_plausible_merge("W24X5520") is False

    def test_implausible_w_shape_concatenated(self):
        """W24X55 + '20' grid label should not merge to W24X5520."""
        assert _is_plausible_merge("W24X5520") is False

    def test_non_steel_text(self):
        assert _is_plausible_merge("FRAMING") is False

    def test_boundary_weight(self):
        """W44X335 is the heaviest AISC W-shape — should be plausible."""
        assert _is_plausible_merge("W44X335") is True

    def test_over_boundary_weight(self):
        """W44X500 does not exist — should not be plausible."""
        assert _is_plausible_merge("W44X500") is False


class TestMergeAdjacentWords:
    def test_merge_w_shape(self, split_designation_words):
        merged = _merge_adjacent_words(split_designation_words)
        texts = [w.text for w in merged]
        # Should contain merged "W18X35"
        assert any("W18" in t and "X35" in t for t in texts)

    def test_no_merge_distant(self):
        words = [
            TextWord(text="W18", bbox=BBox(x0=100, y0=200, x1=130, y1=215), page_num=0),
            TextWord(text="X35", bbox=BBox(x0=300, y0=200, x1=330, y1=215), page_num=0),
        ]
        merged = _merge_adjacent_words(words)
        # Gap too large, should not merge
        assert len(merged) == 2

    def test_no_merge_implausible(self):
        """W24X55 + '20' should NOT merge into W24X5520."""
        words = [
            TextWord(text="W24X55", bbox=BBox(x0=100, y0=200, x1=155, y1=215), page_num=0),
            TextWord(text="20", bbox=BBox(x0=160, y0=200, x1=180, y1=215), page_num=0),
        ]
        merged = _merge_adjacent_words(words)
        texts = [w.text for w in merged]
        assert "W24X5520" not in texts
        # Original W24X55 should be preserved
        assert "W24X55" in texts

    def test_merge_valid_hss_triple(self):
        """HSS + 8X4 + X1/4 should merge into HSS8X4X1/4."""
        words = [
            TextWord(text="HSS", bbox=BBox(x0=300, y0=300, x1=330, y1=315), page_num=0),
            TextWord(text="8X4", bbox=BBox(x0=335, y0=300, x1=365, y1=315), page_num=0),
            TextWord(text="X1/4", bbox=BBox(x0=370, y0=300, x1=400, y1=315), page_num=0),
        ]
        merged = _merge_adjacent_words(words)
        texts = [w.text for w in merged]
        assert any("HSS8X4X1/4" in t for t in texts)


class TestDetectProfiles:
    def test_basic_detection(self, sample_words):
        hits = detect_profiles(sample_words, page_num=0)
        designations = {h.designation for h in hits}
        assert "W18X35" in designations
        assert "W14X22" in designations
        assert "W24X68" in designations
        assert "HSS8X4X1/4" in designations
        assert "L4X4X1/4" in designations
        assert "C10X15.3" in designations
        assert "WT9X20" in designations

    def test_no_false_positives(self, sample_words):
        hits = detect_profiles(sample_words, page_num=0)
        designations = {h.designation for h in hits}
        assert "NOT_STEEL" not in designations
        assert "FRAMING" not in designations
        assert "PLAN" not in designations

    def test_weight_extraction(self, sample_words):
        hits = detect_profiles(sample_words, page_num=0)
        w18 = next(h for h in hits if h.designation == "W18X35")
        assert w18.weight_plf == 35.0

    def test_family_assignment(self, sample_words):
        hits = detect_profiles(sample_words, page_num=0)
        families = {h.designation: h.family for h in hits}
        assert families["W18X35"] == ShapeFamily.W
        assert families["HSS8X4X1/4"] == ShapeFamily.HSS_RECT
        assert families["L4X4X1/4"] == ShapeFamily.L
        assert families["C10X15.3"] == ShapeFamily.C

    def test_split_designation(self, split_designation_words):
        hits = detect_profiles(split_designation_words, page_num=0)
        designations = {h.designation for h in hits}
        # Should detect the merged W18X35
        assert "W18X35" in designations

    def test_empty_input(self):
        hits = detect_profiles([], page_num=0)
        assert hits == []
