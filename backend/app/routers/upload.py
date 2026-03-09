import uuid

from fastapi import APIRouter, HTTPException, UploadFile

from app.config import settings
from app.dependencies import job_store
from app.schemas import JobStatus, UploadResponse
from services.pipeline_runner import start_pipeline

router = APIRouter(prefix="/api", tags=["upload"])


@router.post("/upload", response_model=UploadResponse)
async def upload_pdf(file: UploadFile) -> UploadResponse:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted.")

    content = await file.read()
    size_mb = len(content) / (1024 * 1024)
    if size_mb > settings.max_upload_size_mb:
        raise HTTPException(
            status_code=413,
            detail=f"File too large ({size_mb:.1f} MB). Max is {settings.max_upload_size_mb} MB.",
        )

    job_id = uuid.uuid4().hex[:12]
    job_output_dir = settings.output_dir / job_id
    job_output_dir.mkdir(parents=True, exist_ok=True)

    pdf_path = settings.upload_dir / f"{job_id}.pdf"
    pdf_path.write_bytes(content)

    job = job_store.create(job_id=job_id, pdf_path=pdf_path, output_dir=job_output_dir)
    start_pipeline(job)

    return UploadResponse(job_id=job_id, status=JobStatus.QUEUED)
