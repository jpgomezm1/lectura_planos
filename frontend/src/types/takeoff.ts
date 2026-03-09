export interface SteelItem {
  designation: string;
  family: string;
  category: string;
  length_ft: number;
  weight_plf: number;
  total_lbs: number;
  total_tons: number;
  page_num: number;
  grid_location: string;
  count: number;
}

export interface SummaryEntry {
  designation: string;
  family: string;
  category: string;
  count: number;
  total_length_ft: number;
  weight_plf: number;
  total_lbs: number;
  total_tons: number;
}

export interface ValidationIssue {
  severity: "ERROR" | "WARNING" | "INFO";
  message: string;
  page_num: number | null;
  element: string | null;
}

export interface PageClassification {
  page_num: number;
  page_type: string;
  confidence: number;
  sheet_id: string;
  title: string;
}

export interface JobMeta {
  total_items: number;
  total_tons: number;
  total_lbs: number;
  unique_designations: number;
  pages_processed: number;
}

export interface JobStatusResponse {
  job_id: string;
  status: "queued" | "processing" | "completed" | "failed";
  current_step: number;
  total_steps: number;
  step_label: string;
  error: string | null;
}

export interface JobResultResponse {
  job_id: string;
  status: string;
  meta: JobMeta;
  summary: SummaryEntry[];
  items: SteelItem[];
  validation_issues: ValidationIssue[];
  page_classifications: PageClassification[];
}

export type DownloadFormat = "xlsx" | "csv-detail" | "csv-summary" | "json" | "validation";
