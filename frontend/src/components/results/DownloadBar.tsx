"use client";

import { useState, useRef, useEffect } from "react";
import { getDownloadUrl } from "@/lib/api";
import type { DownloadFormat } from "@/types/takeoff";

interface DownloadBarProps {
  jobId: string;
}

const formats: { fmt: DownloadFormat; label: string; desc: string; icon: string; iconColor: string }[] = [
  { fmt: "xlsx",        label: "Excel (.xlsx)",      desc: "Full workbook",       icon: "XLS", iconColor: "bg-success/15 text-success" },
  { fmt: "csv-detail",  label: "CSV Detail",         desc: "All line items",      icon: "CSV", iconColor: "bg-steel-600/15 text-steel-600" },
  { fmt: "csv-summary", label: "CSV Summary",        desc: "Grouped by profile",  icon: "CSV", iconColor: "bg-steel-600/15 text-steel-600" },
  { fmt: "json",        label: "JSON",               desc: "Machine-readable",    icon: "{ }", iconColor: "bg-warning/15 text-warning" },
  { fmt: "validation",  label: "Validation Report",  desc: "Issues & warnings",   icon: "TXT", iconColor: "bg-danger/15 text-danger" },
];

export default function DownloadBar({ jobId }: DownloadBarProps) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    if (open) document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [open]);

  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-2 px-4 py-2 bg-steel-800 text-white rounded-lg text-sm font-medium hover:bg-steel-900 transition-colors active:scale-[0.98]"
      >
        <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
        </svg>
        Export
        <svg className={`w-3 h-3 transition-transform duration-200 ${open ? "rotate-180" : ""}`} fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      {open && (
        <div className="absolute right-0 mt-2 bg-white rounded-xl shadow-xl border border-border p-2 min-w-[260px] z-50 animate-scale-in">
          {formats.map(({ fmt, label, desc, icon, iconColor }) => (
            <a
              key={fmt}
              href={getDownloadUrl(jobId, fmt)}
              download
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center gap-3 px-3 py-2.5 rounded-lg hover:bg-muted transition-colors group"
              onClick={() => setOpen(false)}
            >
              <span className={`text-xs font-mono font-bold px-2 py-1 rounded-md ${iconColor}`}>
                {icon}
              </span>
              <div>
                <div className="text-sm font-medium text-steel-900 group-hover:text-steel-800">{label}</div>
                <div className="text-xs text-muted-foreground">{desc}</div>
              </div>
            </a>
          ))}
        </div>
      )}
    </div>
  );
}
