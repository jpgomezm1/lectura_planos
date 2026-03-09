"use client";

import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import type { ValidationIssue } from "@/types/takeoff";

interface ValidationPanelProps {
  issues: ValidationIssue[];
}

const SEVERITY_ORDER = ["ERROR", "WARNING", "INFO"] as const;
const SEVERITY_STYLES: Record<string, { badge: string; bg: string; border: string; pip: string; headerBg: string }> = {
  ERROR:   { badge: "bg-danger hover:bg-danger text-white",     bg: "bg-red-50",   border: "border-danger",  pip: "bg-danger",  headerBg: "bg-danger/5" },
  WARNING: { badge: "bg-warning hover:bg-warning text-white",   bg: "bg-amber-50", border: "border-warning", pip: "bg-warning", headerBg: "bg-warning/5" },
  INFO:    { badge: "bg-steel-600 hover:bg-steel-600 text-white", bg: "bg-blue-50",  border: "border-steel-600", pip: "bg-steel-600", headerBg: "bg-steel-600/5" },
};

export default function ValidationPanel({ issues }: ValidationPanelProps) {
  const [collapsed, setCollapsed] = useState(false);

  const grouped = SEVERITY_ORDER.reduce<Record<string, ValidationIssue[]>>(
    (acc, sev) => {
      const matching = issues.filter((i) => i.severity === sev);
      if (matching.length > 0) acc[sev] = matching;
      return acc;
    },
    {}
  );

  const counts = {
    ERROR: issues.filter((i) => i.severity === "ERROR").length,
    WARNING: issues.filter((i) => i.severity === "WARNING").length,
    INFO: issues.filter((i) => i.severity === "INFO").length,
  };

  // Determine max severity for border color
  const maxSeverity = counts.ERROR > 0 ? "ERROR" : counts.WARNING > 0 ? "WARNING" : "INFO";
  const maxStyle = SEVERITY_STYLES[maxSeverity];

  return (
    <div className={`bg-white rounded-xl border border-border border-l-4 ${maxStyle.border} animate-fade-in animation-fill-both`}>
      <button
        onClick={() => setCollapsed((c) => !c)}
        className={`w-full flex items-center justify-between p-4 text-left hover:bg-muted/50 transition-colors rounded-t-xl ${maxStyle.headerBg}`}
      >
        <div className="flex items-center gap-3">
          <h3 className="text-sm font-semibold text-steel-900">
            Validation Issues
          </h3>
          <div className="flex gap-1.5">
            {counts.ERROR > 0 && (
              <Badge className={SEVERITY_STYLES.ERROR.badge}>
                {counts.ERROR} errors
              </Badge>
            )}
            {counts.WARNING > 0 && (
              <Badge className={SEVERITY_STYLES.WARNING.badge}>
                {counts.WARNING} warnings
              </Badge>
            )}
            {counts.INFO > 0 && (
              <Badge className={SEVERITY_STYLES.INFO.badge}>
                {counts.INFO} info
              </Badge>
            )}
          </div>
        </div>
        <svg
          className={`w-4 h-4 text-muted-foreground transition-transform duration-200 ${collapsed ? "" : "rotate-180"}`}
          fill="none"
          viewBox="0 0 24 24"
          stroke="currentColor"
          strokeWidth={2}
        >
          <path strokeLinecap="round" strokeLinejoin="round" d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      <div
        className={`transition-all duration-300 overflow-hidden ${
          collapsed ? "max-h-0" : "max-h-[2000px]"
        }`}
      >
        <div className="border-t border-border divide-y divide-border">
          {Object.entries(grouped).map(([severity, items]) => {
            const style = SEVERITY_STYLES[severity];
            return (
              <div key={severity} className="p-4">
                <h4 className="text-xs font-semibold text-muted-foreground uppercase mb-2">
                  {severity} ({items.length})
                </h4>
                <div className="space-y-1.5">
                  {items.map((issue, i) => (
                    <div
                      key={i}
                      className={`flex text-sm rounded-lg overflow-hidden ${style?.bg || "bg-muted"}`}
                    >
                      <div className={`w-1 shrink-0 ${style?.pip || "bg-muted-foreground"}`} />
                      <div className="px-3 py-2">
                        <span className="text-steel-900">{issue.message}</span>
                        {issue.page_num && (
                          <span className="text-muted-foreground ml-2">
                            (p.{issue.page_num})
                          </span>
                        )}
                        {issue.element && (
                          <span className="text-muted-foreground ml-1">
                            [{issue.element}]
                          </span>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
