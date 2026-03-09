from pathlib import Path

from app.dependencies import job_store
from app.schemas import JobStatus


def test_status_completed_job(client, completed_job):
    resp = client.get(f"/api/jobs/{completed_job}/status")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed"
    assert data["current_step"] == 9
    assert data["total_steps"] == 9


def test_status_not_found(client):
    resp = client.get("/api/jobs/nonexistent/status")
    assert resp.status_code == 404


def test_result_completed_job(client, completed_job):
    resp = client.get(f"/api/jobs/{completed_job}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "completed"
    assert data["meta"]["total_items"] == 2
    assert len(data["items"]) == 2
    assert len(data["summary"]) == 2
    assert len(data["validation_issues"]) == 1


def test_result_processing_job(client, tmp_path):
    job_id = "processing1"
    job_store.create(job_id=job_id, pdf_path=tmp_path / "x.pdf", output_dir=tmp_path)
    job_store.update(job_id, status=JobStatus.PROCESSING, current_step=3, step_label="Extraccion de tablas")

    resp = client.get(f"/api/jobs/{job_id}")
    assert resp.status_code == 409


def test_status_failed_job(client, tmp_path):
    job_id = "failed1"
    job_store.create(job_id=job_id, pdf_path=tmp_path / "x.pdf", output_dir=tmp_path)
    job_store.update(job_id, status=JobStatus.FAILED, error="PDF corrupted")

    resp = client.get(f"/api/jobs/{job_id}/status")
    data = resp.json()
    assert data["status"] == "failed"
    assert data["error"] == "PDF corrupted"
