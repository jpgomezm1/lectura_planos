"use client";

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { SteelItem } from "@/types/takeoff";
import { formatTons, formatPercent } from "@/lib/formatters";

interface CategoryBreakdownProps {
  items: SteelItem[];
}

const CATEGORY_COLORS: Record<string, { bar: string; dot: string }> = {
  BEAM:   { bar: "bg-beam",   dot: "bg-beam" },
  COLUMN: { bar: "bg-column", dot: "bg-column" },
  BRACE:  { bar: "bg-brace",  dot: "bg-brace" },
  MISC:   { bar: "bg-misc",   dot: "bg-misc" },
};

const fallbackColor = { bar: "bg-misc", dot: "bg-misc" };

export default function CategoryBreakdown({ items }: CategoryBreakdownProps) {
  const categories = items.reduce<
    Record<string, { count: number; tons: number }>
  >((acc, item) => {
    const cat = item.category;
    if (!acc[cat]) acc[cat] = { count: 0, tons: 0 };
    acc[cat].count += item.count;
    acc[cat].tons += item.total_tons;
    return acc;
  }, {});

  const totalTons = Object.values(categories).reduce((s, c) => s + c.tons, 0) || 1;

  const sorted = Object.entries(categories).sort(([, a], [, b]) => b.tons - a.tons);

  return (
    <Card className="bg-white border-border animate-fade-in animation-fill-both">
      <CardHeader>
        <CardTitle className="text-sm font-semibold text-steel-900">
          Category Breakdown
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-5">
        {/* Stacked bar */}
        <div className="w-full h-6 rounded-full overflow-hidden flex bg-muted">
          {sorted.map(([cat, data]) => {
            const pct = (data.tons / totalTons) * 100;
            const colors = CATEGORY_COLORS[cat] || fallbackColor;
            return (
              <div
                key={cat}
                className={`${colors.bar} h-full transition-all duration-500 first:rounded-l-full last:rounded-r-full`}
                style={{ width: `${pct}%` }}
                title={`${cat}: ${formatTons(data.tons)} tons (${formatPercent(pct)})`}
              />
            );
          })}
        </div>

        {/* Detail rows */}
        <div className="space-y-3">
          {sorted.map(([cat, data]) => {
            const pct = (data.tons / totalTons) * 100;
            const colors = CATEGORY_COLORS[cat] || fallbackColor;
            return (
              <div key={cat} className="flex items-center justify-between text-sm">
                <div className="flex items-center gap-2">
                  <span className={`w-3 h-3 rounded-full ${colors.dot}`} />
                  <span className="font-medium text-steel-900">{cat}</span>
                </div>
                <div className="flex items-center gap-3 text-muted-foreground tabular-nums">
                  <span>{formatPercent(pct)}</span>
                  <span>{formatTons(data.tons)} t</span>
                  <span className="text-xs">{data.count} items</span>
                </div>
              </div>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}
