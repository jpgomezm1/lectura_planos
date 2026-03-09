

def test_download_xlsx(client, completed_job):
    resp = client.get(f"/api/jobs/{completed_job}/download/xlsx")
    assert resp.status_code == 200
    assert "spreadsheetml" in resp.headers["content-type"]


def test_download_csv_detail(client, completed_job):
    resp = client.get(f"/api/jobs/{completed_job}/download/csv-detail")
    assert resp.status_code == 200
    assert "csv" in resp.headers["content-type"]


def test_download_csv_summary(client, completed_job):
    resp = client.get(f"/api/jobs/{completed_job}/download/csv-summary")
    assert resp.status_code == 200


def test_download_json(client, completed_job):
    resp = client.get(f"/api/jobs/{completed_job}/download/json")
    assert resp.status_code == 200
    assert "json" in resp.headers["content-type"]


def test_download_validation(client, completed_job):
    resp = client.get(f"/api/jobs/{completed_job}/download/validation")
    assert resp.status_code == 200
    assert "text" in resp.headers["content-type"]


def test_download_invalid_format(client, completed_job):
    resp = client.get(f"/api/jobs/{completed_job}/download/docx")
    assert resp.status_code == 400


def test_download_not_found_job(client):
    resp = client.get("/api/jobs/nope/download/xlsx")
    assert resp.status_code == 404
