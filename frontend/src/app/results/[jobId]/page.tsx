"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { getJobResult } from "@/lib/api";
import type { JobResultResponse } from "@/types/takeoff";
import SummaryCards from "@/components/results/SummaryCards";
import CategoryBreakdown from "@/components/results/CategoryBreakdown";
import ItemsTable from "@/components/results/ItemsTable";
import ValidationPanel from "@/components/results/ValidationPanel";
import DownloadBar from "@/components/results/DownloadBar";

function SkeletonCard() {
  return <div className="h-28 rounded-xl bg-muted animate-pulse" />;
}

function SkeletonBlock({ className }: { className?: string }) {
  return <div className={`rounded-xl bg-muted animate-pulse ${className || ""}`} />;
}

export default function ResultsPage() {
  const params = useParams();
  const router = useRouter();
  const jobId = params.jobId as string;
  const [data, setData] = useState<JobResultResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    getJobResult(jobId)
      .then(setData)
      .catch((err) => setError(err.message));
  }, [jobId]);

  const copyJobId = () => {
    navigator.clipboard.writeText(jobId);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  if (error) {
    return (
      <div className="max-w-7xl mx-auto px-6 py-16 text-center">
        <p className="text-danger">{error}</p>
      </div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto px-6 py-8 space-y-6">
      {/* Header bar */}
      <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 animate-fade-in">
        <div className="flex items-center gap-4">
          <button
            onClick={() => router.push("/")}
            className="flex items-center gap-1.5 text-sm text-muted-foreground hover:text-steel-900 transition-colors active:scale-[0.98]"
          >
            <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M10 19l-7-7m0 0l7-7m-7 7h18" />
            </svg>
            Back
          </button>
          <h2 className="text-xl font-bold text-steel-900">
            Takeoff Results
          </h2>
          <button
            onClick={copyJobId}
            className="text-xs text-muted-foreground font-mono bg-muted px-2 py-1 rounded-md hover:bg-steel-100 transition-colors cursor-pointer"
            title="Click to copy Job ID"
          >
            {copied ? "Copied!" : `Job: ${jobId.slice(0, 8)}...`}
          </button>
        </div>
        {data && <DownloadBar jobId={jobId} />}
      </div>

      {/* Loading skeleton */}
      {!data ? (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <SkeletonCard />
            <SkeletonCard />
            <SkeletonCard />
            <SkeletonCard />
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <SkeletonBlock className="h-64" />
            <SkeletonBlock className="lg:col-span-2 h-64" />
          </div>
          <SkeletonBlock className="h-96" />
        </div>
      ) : (
        <>
          {/* KPI Cards */}
          <SummaryCards meta={data.meta} />

          {/* Middle row: Category + Validation */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 animate-fade-in animation-fill-both stagger-2">
            <div className="lg:col-span-1">
              <CategoryBreakdown items={data.items} />
            </div>
            <div className="lg:col-span-2">
              {data.validation_issues.length > 0 ? (
                <ValidationPanel issues={data.validation_issues} />
              ) : (
                <div className="bg-white rounded-xl border border-border p-6 flex items-center justify-center h-full">
                  <div className="text-center">
                    <div className="w-10 h-10 rounded-full bg-success/10 flex items-center justify-center mx-auto mb-2">
                      <svg className="w-5 h-5 text-success" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                        <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
                      </svg>
                    </div>
                    <p className="text-sm font-medium text-steel-900">No Validation Issues</p>
                    <p className="text-xs text-muted-foreground mt-1">All checks passed successfully</p>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Items Table */}
          <ItemsTable items={data.items} summary={data.summary} />
        </>
      )}
    </div>
  );
}
