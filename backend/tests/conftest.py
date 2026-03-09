import io
from dataclasses import dataclass, field
from typing import Optional
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.dependencies import Job, JobStore, job_store
from app.main import app
from app.schemas import JobStatus


# --- Fake TakeoffResult for mocking ---

@dataclass
class FakeEnum:
    value: str


@dataclass
class FakeSteelItem:
    designation: str = "W14X22"
    family: FakeEnum = field(default_factory=lambda: FakeEnum("W"))
    category: FakeEnum = field(default_factory=lambda: FakeEnum("BEAM"))
    length_ft: float = 15.5
    weight_plf: float = 22.0
    total_lbs: float = 341.0
    total_tons: float = 0.1705
    page_num: int = 5
    grid_location: str = "A1"
    count: int = 1


@dataclass
class FakePageClassification:
    page_num: int = 1
    page_type: FakeEnum = field(default_factory=lambda: FakeEnum("FRAMING_PLAN"))
    confidence: float = 0.95
    sheet_id: str = "S201"
    title: str = "Second Floor Framing"


@dataclass
class FakeScaleInfo:
    page_num: int = 1
    px_per_foot: float = 12.0
    source: str = "dimension_text"
    confidence: float = 1.0


@dataclass
class FakeValidationIssue:
    severity: str = "WARNING"
    message: str = "Short beam detected"
    page_num: Optional[int] = 5
    element: Optional[str] = "W14X22"


@dataclass
class FakeTakeoffResult:
    items: list = field(default_factory=lambda: [FakeSteelItem(), FakeSteelItem(designation="W24X55", length_ft=25.0, weight_plf=55.0, total_lbs=1375.0, total_tons=0.6875)])
    page_classifications: list = field(default_factory=lambda: [FakePageClassification()])
    scale_info: list = field(default_factory=lambda: [FakeScaleInfo()])
    validation_issues: list = field(default_factory=lambda: [FakeValidationIssue()])
    total_tons: float = 0.858
    total_items: int = 2
    api_calls_used: int = 0
    api_tokens_used: int = 0


FAKE_RESULT = FakeTakeoffResult()

FAKE_SERIALIZED = {
    "meta": {
        "total_items": 2,
        "total_tons": 0.86,
        "total_lbs": 1716.0,
        "unique_designations": 2,
        "pages_processed": 1,
    },
    "summary": [
        {
            "designation": "W24X55",
            "family": "W",
            "category": "BEAM",
            "count": 1,
            "total_length_ft": 25.0,
            "weight_plf": 55.0,
            "total_lbs": 1375.0,
            "total_tons": 0.6875,
        },
        {
            "designation": "W14X22",
            "family": "W",
            "category": "BEAM",
            "count": 1,
            "total_length_ft": 15.5,
            "weight_plf": 22.0,
            "total_lbs": 341.0,
            "total_tons": 0.1705,
        },
    ],
    "items": [
        {
            "designation": "W14X22",
            "family": "W",
            "category": "BEAM",
            "length_ft": 15.5,
            "weight_plf": 22.0,
            "total_lbs": 341.0,
            "total_tons": 0.1705,
            "page_num": 5,
            "grid_location": "A1",
            "count": 1,
        },
        {
            "designation": "W24X55",
            "family": "W",
            "category": "BEAM",
            "length_ft": 25.0,
            "weight_plf": 55.0,
            "total_lbs": 1375.0,
            "total_tons": 0.6875,
            "page_num": 5,
            "grid_location": "A1",
            "count": 1,
        },
    ],
    "validation_issues": [
        {
            "severity": "WARNING",
            "message": "Short beam detected",
            "page_num": 5,
            "element": "W14X22",
        }
    ],
    "page_classifications": [
        {
            "page_num": 1,
            "page_type": "FRAMING_PLAN",
            "confidence": 0.95,
            "sheet_id": "S201",
            "title": "Second Floor Framing",
        }
    ],
}


@pytest.fixture()
def client():
    return TestClient(app)


@pytest.fixture()
def sample_pdf_bytes():
    """Minimal valid PDF bytes."""
    return (
        b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
        b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
        b"3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R>>endobj\n"
        b"xref\n0 4\n0000000000 65535 f \n"
        b"0000000009 00000 n \n0000000058 00000 n \n0000000115 00000 n \n"
        b"trailer<</Size 4/Root 1 0 R>>\nstartxref\n190\n%%EOF"
    )


@pytest.fixture()
def completed_job(tmp_path):
    """Create a completed job in the store with fake output files."""
    job_id = "test123"
    output_dir = tmp_path / job_id
    output_dir.mkdir()

    # Create fake output files
    (output_dir / "steel_takeoff.xlsx").write_bytes(b"fake-xlsx")
    (output_dir / "steel_takeoff_detail.csv").write_text("header\nrow1")
    (output_dir / "steel_takeoff_summary.csv").write_text("header\nrow1")
    (output_dir / "steel_takeoff.json").write_text("{}")
    (output_dir / "validation_report.txt").write_text("OK")

    job = job_store.create(job_id=job_id, pdf_path=tmp_path / "test.pdf", output_dir=output_dir)
    job_store.update(
        job_id,
        status=JobStatus.COMPLETED,
        current_step=9,
        step_label="Completado",
        result=FAKE_SERIALIZED,
        summary=FAKE_SERIALIZED["summary"],
    )
    return job_id
