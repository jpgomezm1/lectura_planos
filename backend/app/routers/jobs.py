from fastapi import APIRouter, HTTPException

from app.dependencies import job_store
from app.schemas import JobResultResponse, JobStatusResponse

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


@router.get("/{job_id}/status", response_model=JobStatusResponse)
async def get_job_status(job_id: str) -> JobStatusResponse:
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return JobStatusResponse(
        job_id=job.job_id,
        status=job.status,
        current_step=job.current_step,
        total_steps=job.total_steps,
        step_label=job.step_label,
        error=job.error,
    )


@router.get("/{job_id}", response_model=JobResultResponse)
async def get_job_result(job_id: str) -> JobResultResponse:
    job = job_store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    if job.status != "completed":
        raise HTTPException(
            status_code=409,
            detail=f"Job is not completed yet (status={job.status}).",
        )
    r = job.result
    return JobResultResponse(
        job_id=job.job_id,
        status=job.status,
        meta=r["meta"],
        summary=r["summary"],
        items=r["items"],
        validation_issues=r["validation_issues"],
        page_classifications=r["page_classifications"],
    )
