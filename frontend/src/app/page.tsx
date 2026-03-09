"use client";

import { useState } from "react";
import DropZone from "@/components/upload/DropZone";
import UploadProgress from "@/components/upload/UploadProgress";
import { uploadPdf } from "@/lib/api";

export default function Home() {
  const [file, setFile] = useState<File | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleUpload = async () => {
    if (!file) return;
    setUploading(true);
    setError(null);
    try {
      const { job_id } = await uploadPdf(file);
      setJobId(job_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto px-6 py-16 animate-fade-in">
      {!jobId ? (
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-10 items-start">
          {/* Left column - info */}
          <div className="lg:col-span-2 space-y-6">
            <div className="border-l-4 border-steel-600 pl-5">
              <h2 className="text-2xl font-bold text-steel-900 mb-2">
                Steel Quantity Takeoff
              </h2>
              <p className="text-muted-foreground text-sm leading-relaxed">
                Upload structural steel PDF plans to extract quantities, weights,
                and generate detailed reports.
              </p>
            </div>

            <div className="space-y-4 pl-5">
              <div className="flex items-start gap-3">
                <div className="w-8 h-8 rounded-lg bg-steel-600/10 flex items-center justify-center shrink-0 mt-0.5">
                  <svg className="w-4 h-4 text-steel-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
                  </svg>
                </div>
                <div>
                  <p className="text-sm font-medium text-steel-900">PDF Plan Extraction</p>
                  <p className="text-xs text-muted-foreground">Automatic detection of structural steel members from plan sheets</p>
                </div>
              </div>

              <div className="flex items-start gap-3">
                <div className="w-8 h-8 rounded-lg bg-success/10 flex items-center justify-center shrink-0 mt-0.5">
                  <svg className="w-4 h-4 text-success" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M3 6l3 1m0 0l-3 9a5.002 5.002 0 006.001 0M6 7l3 9M6 7l6-2m6 2l3-1m-3 1l-3 9a5.002 5.002 0 006.001 0M18 7l3 9m-3-9l-6-2m0-2v2m0 16V5m0 16H9m3 0h3" />
                  </svg>
                </div>
                <div>
                  <p className="text-sm font-medium text-steel-900">Weight Calculation</p>
                  <p className="text-xs text-muted-foreground">Precise tonnage computation using AISC steel database</p>
                </div>
              </div>

              <div className="flex items-start gap-3">
                <div className="w-8 h-8 rounded-lg bg-warning/10 flex items-center justify-center shrink-0 mt-0.5">
                  <svg className="w-4 h-4 text-warning" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
                  </svg>
                </div>
                <div>
                  <p className="text-sm font-medium text-steel-900">Multi-format Export</p>
                  <p className="text-xs text-muted-foreground">Download results as Excel, CSV, JSON, or validation reports</p>
                </div>
              </div>
            </div>
          </div>

          {/* Right column - upload */}
          <div className="lg:col-span-3 space-y-5">
            <DropZone onFileSelected={setFile} disabled={uploading} />

            {file && !uploading && (
              <div className="flex justify-center">
                <button
                  onClick={handleUpload}
                  className="flex items-center gap-2 bg-steel-800 hover:bg-steel-900 text-white px-8 py-2.5 rounded-lg font-medium shadow-sm hover:shadow-md transition-all active:scale-[0.98]"
                >
                  Process PDF
                  <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                    <path strokeLinecap="round" strokeLinejoin="round" d="M14 5l7 7m0 0l-7 7m7-7H3" />
                  </svg>
                </button>
              </div>
            )}

            {uploading && (
              <div className="flex items-center justify-center gap-2 text-sm text-muted-foreground">
                <svg className="w-4 h-4 animate-spin" fill="none" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                </svg>
                Uploading...
              </div>
            )}

            {error && (
              <p className="text-center text-sm text-danger">{error}</p>
            )}
          </div>
        </div>
      ) : (
        <UploadProgress jobId={jobId} />
      )}
    </div>
  );
}
