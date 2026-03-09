"""Wrapper that runs steel_takeoff.pipeline.run() in a background thread."""

import logging
import sys
import threading
import traceback
from dataclasses import asdict
from pathlib import Path

from app.dependencies import PIPELINE_STEPS, Job, job_store
from app.schemas import JobStatus

logger = logging.getLogger(__name__)

# Ensure the project root is on sys.path so we can import steel_takeoff
_project_root = str(Path(__file__).resolve().parent.parent.parent)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)


def _serialize_result(result: object) -> dict:
    """Convert a TakeoffResult dataclass to a JSON-serializable dict."""
    from steel_takeoff.modules.quantity_engine import aggregate_summary

    raw = asdict(result)

    # Convert enum values to strings
    for item in raw.get("items", []):
        for key in ("family", "category"):
            val = item.get(key)
            if hasattr(val, "value"):
                item[key] = val.value
            elif isinstance(val, str):
                pass

    for pc in raw.get("page_classifications", []):
        pt = pc.get("page_type")
        if hasattr(pt, "value"):
            pc["page_type"] = pt.value

    # Build summary
    summary = aggregate_summary(result.items)

    return {
        "meta": {
            "total_items": result.total_items,
            "total_tons": round(result.total_tons, 2),
            "total_lbs": round(result.total_tons * 2000, 2),
            "unique_designations": summary["unique_designations"],
            "pages_processed": len(result.page_classifications),
        },
        "summary": summary["by_designation"],
        "items": raw["items"],
        "validation_issues": raw["validation_issues"],
        "page_classifications": raw["page_classifications"],
    }


def _run_pipeline(job: Job) -> None:
    """Execute the pipeline and update job state. Runs in a background thread."""
    try:
        job_store.update(
            job.job_id,
            status=JobStatus.PROCESSING,
            current_step=1,
            step_label=PIPELINE_STEPS[0],
        )

        from steel_takeoff.pipeline import run as pipeline_run

        # Hook into pipeline progress via logging
        # The pipeline logs "PASO N:" for each step
        class StepTracker(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                msg = record.getMessage()
                if "PASO" in msg and ":" in msg:
                    try:
                        paso_part = msg.split("PASO")[1].split(":")[0].strip()
                        step_num = int(paso_part)
                        if 1 <= step_num <= len(PIPELINE_STEPS):
                            job_store.update(
                                job.job_id,
                                current_step=step_num,
                                step_label=PIPELINE_STEPS[step_num - 1],
                            )
                    except (ValueError, IndexError):
                        pass

        tracker = StepTracker()
        logging.getLogger("steel_takeoff").addHandler(tracker)

        try:
            result = pipeline_run(
                pdf_path=str(job.pdf_path),
                output_dir=str(job.output_dir),
                debug=False,
                api_key=None,
                floors=1,
            )
        finally:
            logging.getLogger("steel_takeoff").removeHandler(tracker)

        serialized = _serialize_result(result)

        job_store.update(
            job.job_id,
            status=JobStatus.COMPLETED,
            current_step=len(PIPELINE_STEPS),
            step_label="Completado",
            result=serialized,
            summary=serialized["summary"],
        )

    except Exception as exc:
        logger.exception("Pipeline failed for job %s", job.job_id)
        job_store.update(
            job.job_id,
            status=JobStatus.FAILED,
            error=str(exc),
            step_label="Error",
        )


def start_pipeline(job: Job) -> None:
    """Launch the pipeline in a daemon thread."""
    thread = threading.Thread(target=_run_pipeline, args=(job,), daemon=True)
    thread.start()
