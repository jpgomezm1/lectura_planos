from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app.dependencies import job_store

router = APIRouter(prefix="/api/jobs", tags=["downloads"])

FORMAT_MAP = {
    "xlsx": ("steel_takeoff.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "csv-detail": ("steel_takeoff_detail.csv", "text/csv"),
    "csv-summary": ("steel_takeoff_summary.csv", "text/csv"),
    "json": ("steel_takeoff.json", "application/json"),
    "validation": ("validation_report.txt", "text/plain"),
}


@router.get("/{job_id}/download/{fmt}")
async def download_file(job_id: str, fmt: str) -> FileResponse:
    if fmt not in FORMAT_MAP:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid format '{fmt}'. Valid: {', '.join(FORMAT_MAP)}",
        )

    job = job_store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    if job.status != "completed":
        raise HTTPException(status_code=409, detail="Job is not completed yet.")

    filename, media_type = FORMAT_MAP[fmt]
    file_path = job.output_dir / filename

    if not file_path.exists():
        raise HTTPException(status_code=404, detail=f"Output file '{filename}' not found.")

    return FileResponse(
        path=str(file_path),
        media_type=media_type,
        filename=filename,
    )
