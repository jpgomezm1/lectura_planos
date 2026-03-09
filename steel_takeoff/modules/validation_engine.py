"""Module 8: Sanity checks, outlier detection, and validation."""

from __future__ import annotations

import logging
from typing import Optional

import numpy as np

from ..config import (
    BEAM_LENGTH_RANGE_FT,
    COLUMN_HEIGHT_RANGE_FT,
    EXPECTED_TONNAGE_RANGE,
    SCALE_CONSISTENCY_THRESHOLD,
    W_SHAPE_WEIGHT_RANGE_PLF,
    ZSCORE_OUTLIER_THRESHOLD,
)
from ..models import (
    ElementCategory,
    ScaleInfo,
    ShapeFamily,
    SteelItem,
    ValidationIssue,
)

logger = logging.getLogger(__name__)


def validate_items(
    items: list[SteelItem],
    scales: Optional[list[ScaleInfo]] = None,
) -> list[ValidationIssue]:
    """Run all validation checks on steel items."""
    issues: list[ValidationIssue] = []

    issues.extend(_check_length_ranges(items))
    issues.extend(_check_weight_ranges(items))
    issues.extend(_check_zero_values(items))
    issues.extend(_check_outliers(items))
    issues.extend(_check_total_tonnage(items))

    if scales:
        issues.extend(_check_scale_consistency(scales))

    # Summary
    errors = sum(1 for i in issues if i.severity == "ERROR")
    warnings = sum(1 for i in issues if i.severity == "WARNING")
    info = sum(1 for i in issues if i.severity == "INFO")
    logger.info(
        "Validation: %d errors, %d warnings, %d info", errors, warnings, info,
    )

    return issues


def _check_length_ranges(items: list[SteelItem]) -> list[ValidationIssue]:
    """Check beam/column lengths are within expected ranges."""
    issues: list[ValidationIssue] = []

    for item in items:
        if item.length_ft <= 0:
            continue

        if item.category == ElementCategory.BEAM:
            lo, hi = BEAM_LENGTH_RANGE_FT
            if not (lo <= item.length_ft <= hi):
                issues.append(ValidationIssue(
                    severity="WARNING",
                    message=(
                        f"Beam {item.designation} length {item.length_ft:.1f} ft "
                        f"outside expected range ({lo}-{hi} ft)"
                    ),
                    page_num=item.page_num,
                    element=item.designation,
                ))

        elif item.category == ElementCategory.COLUMN:
            lo, hi = COLUMN_HEIGHT_RANGE_FT
            if not (lo <= item.length_ft <= hi):
                issues.append(ValidationIssue(
                    severity="WARNING",
                    message=(
                        f"Column {item.designation} height {item.length_ft:.1f} ft "
                        f"outside expected range ({lo}-{hi} ft)"
                    ),
                    page_num=item.page_num,
                    element=item.designation,
                ))

    return issues


def _check_weight_ranges(items: list[SteelItem]) -> list[ValidationIssue]:
    """Check W-shape weights are within AISC range."""
    issues: list[ValidationIssue] = []
    lo, hi = W_SHAPE_WEIGHT_RANGE_PLF

    for item in items:
        if item.family == ShapeFamily.W and item.weight_plf > 0:
            if not (lo <= item.weight_plf <= hi):
                issues.append(ValidationIssue(
                    severity="ERROR",
                    message=(
                        f"W-shape {item.designation} weight {item.weight_plf:.1f} plf "
                        f"outside AISC range ({lo}-{hi} plf)"
                    ),
                    page_num=item.page_num,
                    element=item.designation,
                ))

    return issues


def _check_zero_values(items: list[SteelItem]) -> list[ValidationIssue]:
    """Check for zero-length or zero-weight items."""
    issues: list[ValidationIssue] = []
    zero_length = 0
    zero_weight = 0

    for item in items:
        if item.length_ft <= 0:
            zero_length += 1
        if item.weight_plf <= 0:
            zero_weight += 1

    if zero_length > 0:
        issues.append(ValidationIssue(
            severity="WARNING",
            message=f"{zero_length} items have zero or unknown length",
        ))

    if zero_weight > 0:
        issues.append(ValidationIssue(
            severity="WARNING",
            message=f"{zero_weight} items have zero or unknown weight per foot",
        ))

    return issues


def _check_outliers(items: list[SteelItem]) -> list[ValidationIssue]:
    """Z-score outlier detection within each shape family."""
    issues: list[ValidationIssue] = []

    # Group by family
    families: dict[str, list[SteelItem]] = {}
    for item in items:
        if item.length_ft > 0:
            key = item.family.value
            families.setdefault(key, []).append(item)

    for family_name, family_items in families.items():
        lengths = np.array([item.length_ft for item in family_items])
        if len(lengths) < 5:
            continue

        mean = np.mean(lengths)
        std = np.std(lengths)
        if std < 0.1:
            continue

        for item in family_items:
            z_score = abs(item.length_ft - mean) / std
            if z_score > ZSCORE_OUTLIER_THRESHOLD:
                issues.append(ValidationIssue(
                    severity="WARNING",
                    message=(
                        f"Outlier: {item.designation} length {item.length_ft:.1f} ft "
                        f"(z-score={z_score:.1f}, family mean={mean:.1f} ft)"
                    ),
                    page_num=item.page_num,
                    element=item.designation,
                ))

    return issues


def _check_total_tonnage(items: list[SteelItem]) -> list[ValidationIssue]:
    """Check if total tonnage is reasonable for building type."""
    issues: list[ValidationIssue] = []
    total_tons = sum(item.total_tons for item in items)

    lo, hi = EXPECTED_TONNAGE_RANGE
    if total_tons < lo:
        issues.append(ValidationIssue(
            severity="WARNING",
            message=(
                f"Total tonnage {total_tons:.1f} tons is below expected range "
                f"({lo}-{hi} tons for 3-story commercial building). "
                f"Some members may be missing."
            ),
        ))
    elif total_tons > hi:
        issues.append(ValidationIssue(
            severity="WARNING",
            message=(
                f"Total tonnage {total_tons:.1f} tons is above expected range "
                f"({lo}-{hi} tons for 3-story commercial building). "
                f"Some members may be duplicated or lengths overestimated."
            ),
        ))
    else:
        issues.append(ValidationIssue(
            severity="INFO",
            message=f"Total tonnage {total_tons:.1f} tons is within expected range ({lo}-{hi} tons).",
        ))

    return issues


def _check_scale_consistency(scales: list[ScaleInfo]) -> list[ValidationIssue]:
    """Check that scale values are consistent across pages."""
    issues: list[ValidationIssue] = []

    if len(scales) < 2:
        return issues

    values = np.array([s.px_per_foot for s in scales])
    median = np.median(values)

    inconsistent = []
    for s in scales:
        deviation = abs(s.px_per_foot - median) / median
        if deviation > SCALE_CONSISTENCY_THRESHOLD:
            inconsistent.append(s)

    if inconsistent:
        pages = [str(s.page_num) for s in inconsistent]
        issues.append(ValidationIssue(
            severity="WARNING",
            message=(
                f"Scale inconsistency on pages {', '.join(pages)} "
                f"(>{SCALE_CONSISTENCY_THRESHOLD*100:.0f}% deviation from median {median:.2f} px/ft)"
            ),
        ))

    return issues


def write_validation_report(
    issues: list[ValidationIssue],
    output_path: str,
    items: Optional[list[SteelItem]] = None,
) -> None:
    """Write validation report to text file."""
    with open(output_path, "w") as f:
        f.write("=" * 70 + "\n")
        f.write("STEEL TAKEOFF VALIDATION REPORT\n")
        f.write("=" * 70 + "\n\n")

        if items:
            total_tons = sum(i.total_tons for i in items)
            total_items = len(items)
            unique = len(set(i.designation for i in items))
            f.write(f"Total Items: {total_items}\n")
            f.write(f"Unique Designations: {unique}\n")
            f.write(f"Total Tonnage: {total_tons:.2f} tons\n")
            f.write(f"Total Weight: {total_tons * 2000:.0f} lbs\n\n")

        # Group by severity
        errors = [i for i in issues if i.severity == "ERROR"]
        warnings = [i for i in issues if i.severity == "WARNING"]
        infos = [i for i in issues if i.severity == "INFO"]

        f.write(f"Errors: {len(errors)}  |  Warnings: {len(warnings)}  |  Info: {len(infos)}\n")
        f.write("-" * 70 + "\n\n")

        for severity, group in [("ERROR", errors), ("WARNING", warnings), ("INFO", infos)]:
            if group:
                f.write(f"[{severity}]\n")
                for issue in group:
                    page_str = f" (page {issue.page_num})" if issue.page_num is not None else ""
                    f.write(f"  - {issue.message}{page_str}\n")
                f.write("\n")

        f.write("=" * 70 + "\n")
        f.write("END OF REPORT\n")

    logger.info("Validation report written to %s", output_path)
