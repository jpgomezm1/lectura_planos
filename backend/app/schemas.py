import enum
from typing import Dict, List, Optional

from pydantic import BaseModel


class JobStatus(str, enum.Enum):
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class UploadResponse(BaseModel):
    job_id: str
    status: JobStatus


class JobStatusResponse(BaseModel):
    job_id: str
    status: JobStatus
    current_step: int
    total_steps: int
    step_label: str
    error: Optional[str] = None


class SteelItemSchema(BaseModel):
    designation: str
    family: str
    category: str
    length_ft: float
    weight_plf: float
    total_lbs: float
    total_tons: float
    page_num: int
    grid_location: str
    count: int


class SummaryEntry(BaseModel):
    designation: str
    family: str
    category: str
    count: int
    total_length_ft: float
    weight_plf: float
    total_lbs: float
    total_tons: float


class ValidationIssueSchema(BaseModel):
    severity: str
    message: str
    page_num: Optional[int] = None
    element: Optional[str] = None


class PageClassificationSchema(BaseModel):
    page_num: int
    page_type: str
    confidence: float
    sheet_id: str
    title: str


class JobResultResponse(BaseModel):
    job_id: str
    status: JobStatus
    meta: Dict
    summary: List[SummaryEntry]
    items: List[SteelItemSchema]
    validation_issues: List[ValidationIssueSchema]
    page_classifications: List[PageClassificationSchema]
