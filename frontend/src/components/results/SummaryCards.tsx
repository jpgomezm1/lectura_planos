"use client";

import { Card, CardContent } from "@/components/ui/card";
import type { JobMeta } from "@/types/takeoff";
import { formatTons, formatNumber } from "@/lib/formatters";

interface SummaryCardsProps {
  meta: JobMeta;
}

const cards = [
  {
    key: "total_tons" as const,
    label: "Total Tonnage",
    format: formatTons,
    unit: "tons",
    hero: true,
    accentClass: "",
    iconBg: "",
    icon: (
      <svg className="w-6 h-6" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M3 6l3 1m0 0l-3 9a5.002 5.002 0 006.001 0M6 7l3 9M6 7l6-2m6 2l3-1m-3 1l-3 9a5.002 5.002 0 006.001 0M18 7l3 9m-3-9l-6-2m0-2v2m0 16V5m0 16H9m3 0h3" />
      </svg>
    ),
  },
  {
    key: "total_items" as const,
    label: "Total Items",
    format: formatNumber,
    unit: "pieces",
    hero: false,
    accentClass: "border-l-4 border-success",
    iconBg: "bg-success/10 text-success",
    icon: (
      <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 10h16M4 14h16M4 18h16" />
      </svg>
    ),
  },
  {
    key: "unique_designations" as const,
    label: "Unique Designations",
    format: formatNumber,
    unit: "types",
    hero: false,
    accentClass: "border-l-4 border-warning",
    iconBg: "bg-warning/10 text-warning",
    icon: (
      <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M7 7h.01M7 3h5c.512 0 1.024.195 1.414.586l7 7a2 2 0 010 2.828l-7 7a2 2 0 01-2.828 0l-7-7A1.994 1.994 0 013 12V7a4 4 0 014-4z" />
      </svg>
    ),
  },
  {
    key: "pages_processed" as const,
    label: "Pages Processed",
    format: formatNumber,
    unit: "pages",
    hero: false,
    accentClass: "border-l-4 border-steel-600",
    iconBg: "bg-steel-600/10 text-steel-600",
    icon: (
      <svg className="w-5 h-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
        <path strokeLinecap="round" strokeLinejoin="round" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
      </svg>
    ),
  },
];

export default function SummaryCards({ meta }: SummaryCardsProps) {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
      {cards.map((c, idx) => (
        <Card
          key={c.key}
          className={`
            animate-fade-in animation-fill-both
            hover:shadow-md hover:-translate-y-0.5 transition-all duration-200
            ${idx === 0 ? "stagger-1" : idx === 1 ? "stagger-2" : idx === 2 ? "stagger-3" : "stagger-4"}
            ${c.hero
              ? "bg-steel-800 text-white border-steel-800"
              : `bg-white border-border ${c.accentClass}`
            }
          `}
        >
          <CardContent className="p-5">
            <div className="flex items-center justify-between mb-3">
              <span className={`text-sm font-medium ${c.hero ? "text-steel-100" : "text-muted-foreground"}`}>
                {c.label}
              </span>
              {c.hero ? (
                <span className="text-white/70">{c.icon}</span>
              ) : (
                <span className={`p-2 rounded-lg ${c.iconBg}`}>{c.icon}</span>
              )}
            </div>
            <div className={`text-3xl font-bold tabular-nums ${c.hero ? "text-white" : "text-steel-900"}`}>
              {c.format(meta[c.key])}
            </div>
            <p className={`text-xs mt-1 ${c.hero ? "text-steel-100" : "text-muted-foreground"}`}>
              {c.unit}
            </p>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}
