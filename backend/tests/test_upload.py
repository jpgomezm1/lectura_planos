from unittest.mock import patch

import pytest


def test_upload_valid_pdf(client, sample_pdf_bytes):
    with patch("app.routers.upload.start_pipeline"):
        resp = client.post(
            "/api/upload",
            files={"file": ("plan.pdf", sample_pdf_bytes, "application/pdf")},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert "job_id" in data
    assert data["status"] == "queued"


def test_upload_rejects_non_pdf(client):
    resp = client.post(
        "/api/upload",
        files={"file": ("image.png", b"fakepng", "image/png")},
    )
    assert resp.status_code == 400
    assert "PDF" in resp.json()["detail"]


def test_upload_rejects_large_file(client):
    # Create content larger than max (default 50 MB)
    with patch("app.routers.upload.settings") as mock_settings:
        mock_settings.max_upload_size_mb = 0  # 0 MB limit
        mock_settings.upload_dir = client.app  # Will not be used due to size check
        resp = client.post(
            "/api/upload",
            files={"file": ("big.pdf", b"%PDF-1.4 some content", "application/pdf")},
        )
    assert resp.status_code == 413
