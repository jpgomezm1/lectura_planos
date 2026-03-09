import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

from .schemas import JobStatus

PIPELINE_STEPS = [
    "Extraccion de geometria",
    "Clasificacion de paginas",
    "Extraccion de tablas",
    "Deteccion de perfiles",
    "Calibracion de escala",
    "Emparejamiento espacial",
    "Calculo de cantidades",
    "Validacion de resultados",
    "Generacion de archivos",
]


@dataclass
class Job:
    job_id: str
    status: JobStatus = JobStatus.QUEUED
    current_step: int = 0
    total_steps: int = len(PIPELINE_STEPS)
    step_label: str = ""
    error: Optional[str] = None
    pdf_path: Optional[Path] = None
    output_dir: Optional[Path] = None
    result: Optional[Dict] = None
    summary: List[Dict] = field(default_factory=list)


class JobStore:
    def __init__(self) -> None:
        self._jobs: Dict[str, Job] = {}
        self._lock = threading.Lock()

    def create(self, job_id: str, pdf_path: Path, output_dir: Path) -> Job:
        job = Job(job_id=job_id, pdf_path=pdf_path, output_dir=output_dir)
        with self._lock:
            self._jobs[job_id] = job
        return job

    def get(self, job_id: str) -> Optional[Job]:
        with self._lock:
            return self._jobs.get(job_id)

    def update(self, job_id: str, **kwargs: Any) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                for k, v in kwargs.items():
                    setattr(job, k, v)


job_store = JobStore()
