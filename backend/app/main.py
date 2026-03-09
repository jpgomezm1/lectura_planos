from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import downloads, jobs, upload

app = FastAPI(
    title="Steel Takeoff API",
    description="API for processing structural steel PDFs",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(upload.router)
app.include_router(jobs.router)
app.include_router(downloads.router)


@app.get("/api/health")
async def health() -> dict:
    return {"status": "ok"}
