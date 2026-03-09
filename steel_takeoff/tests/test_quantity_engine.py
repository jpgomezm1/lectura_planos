"""Tests for the quantity engine module."""

import pytest
from steel_takeoff.models import (
    AISCShape,
    ElementCategory,
    MatchedElement,
    ProfileHit,
    LineSegment,
    BBox,
    ShapeFamily,
    SteelItem,
    ScaleInfo,
)
from steel_takeoff.modules.quantity_engine import (
    compute_item_weight,
    _parse_plate_dimensions,
    _normalize_aisc_key,
    _detect_family,
    aggregate_summary,
)


class TestNormalizeAISCKey:
    def test_basic(self):
        assert _normalize_aisc_key("W18X35") == "W18X35"
        assert _normalize_aisc_key("w18x35") == "W18X35"
        assert _normalize_aisc_key(" W18 X 35 ") == "W18X35"

    def test_hss(self):
        assert _normalize_aisc_key("HSS8X4X1/4") == "HSS8X4X1/4"


class TestDetectFamily:
    def test_w_shape(self):
        assert _detect_family("W18X35") == ShapeFamily.W

    def test_wt_shape(self):
        assert _detect_family("WT9X20") == ShapeFamily.WT

    def test_hss_rect(self):
        assert _detect_family("HSS8X4X1/4") == ShapeFamily.HSS_RECT

    def test_hss_round(self):
        assert _detect_family("HSS6.625X0.250") == ShapeFamily.HSS_ROUND

    def test_angle(self):
        assert _detect_family("L4X4X1/4") == ShapeFamily.L

    def test_channel(self):
        assert _detect_family("C10X15.3") == ShapeFamily.C

    def test_mc_channel(self):
        assert _detect_family("MC10X22") == ShapeFamily.MC

    def test_plate(self):
        assert _detect_family("PL1/2X12") == ShapeFamily.PL


class TestParsePlateDimensions:
    def test_basic_plate(self):
        result = _parse_plate_dimensions("PL1/2X12")
        assert result is not None
        thickness, width, length = result
        assert abs(thickness - 0.5) < 0.01
        assert width == 12.0

    def test_three_dims(self):
        result = _parse_plate_dimensions("PL3/8X6X24")
        assert result is not None
        thickness, width, length = result
        assert abs(thickness - 0.375) < 0.01
        assert width == 6.0
        assert length == 24.0

    def test_decimal_plate(self):
        result = _parse_plate_dimensions("PL0.5X12")
        assert result is not None
        assert result[0] == 0.5

    def test_invalid(self):
        assert _parse_plate_dimensions("W18X35") is None


class TestComputeItemWeight:
    def test_w_shape(self, sample_aisc_db):
        plf, total_lbs, total_tons = compute_item_weight(
            "W18X35", ShapeFamily.W, 20.0, 35.0, sample_aisc_db,
        )
        assert plf == 35.0
        assert abs(total_lbs - 700.0) < 0.01
        assert abs(total_tons - 0.35) < 0.01

    def test_w_shape_from_db(self, sample_aisc_db):
        plf, total_lbs, total_tons = compute_item_weight(
            "W18X35", ShapeFamily.W, 25.0, None, sample_aisc_db,
        )
        assert plf == 35.0  # From AISC DB
        assert abs(total_lbs - 875.0) < 0.01

    def test_w_shape_from_designation(self):
        """Weight extracted from designation when not in DB."""
        plf, total_lbs, total_tons = compute_item_weight(
            "W18X35", ShapeFamily.W, 10.0, None, {},
        )
        assert plf == 35.0  # From designation string
        assert abs(total_lbs - 350.0) < 0.01

    def test_zero_length(self, sample_aisc_db):
        plf, total_lbs, total_tons = compute_item_weight(
            "W18X35", ShapeFamily.W, 0.0, 35.0, sample_aisc_db,
        )
        assert total_lbs == 0.0
        assert total_tons == 0.0

    def test_plate_weight(self):
        """Plate: 1/2" x 12" x 12" = 0.5 * 12 * 12 * 0.2836 ≈ 20.42 lbs"""
        plf, total_lbs, total_tons = compute_item_weight(
            "PL1/2X12", ShapeFamily.PL, 0.0, None, {},
        )
        assert total_lbs > 0


class TestAggregateSummary:
    def test_basic_aggregate(self):
        items = [
            SteelItem(
                designation="W18X35", family=ShapeFamily.W,
                category=ElementCategory.BEAM, length_ft=20.0,
                weight_plf=35.0, total_lbs=700.0, total_tons=0.35,
            ),
            SteelItem(
                designation="W18X35", family=ShapeFamily.W,
                category=ElementCategory.BEAM, length_ft=25.0,
                weight_plf=35.0, total_lbs=875.0, total_tons=0.4375,
            ),
            SteelItem(
                designation="W14X22", family=ShapeFamily.W,
                category=ElementCategory.COLUMN, length_ft=12.0,
                weight_plf=22.0, total_lbs=264.0, total_tons=0.132,
            ),
        ]
        result = aggregate_summary(items)
        assert result["total_items"] == 3
        assert abs(result["total_tons"] - 0.9195) < 0.01
        assert result["unique_designations"] == 2
        assert len(result["by_designation"]) == 2

    def test_empty(self):
        result = aggregate_summary([])
        assert result["total_items"] == 0
        assert result["total_tons"] == 0.0
