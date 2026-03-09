"use client";

import { useMemo, useState } from "react";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Button } from "@/components/ui/button";
import type { SteelItem, SummaryEntry } from "@/types/takeoff";
import { formatTons, formatLbs, formatFeet } from "@/lib/formatters";

interface ItemsTableProps {
  items: SteelItem[];
  summary: SummaryEntry[];
}

type SortDir = "asc" | "desc";
const PAGE_SIZE = 50;

const CATEGORY_DOT: Record<string, string> = {
  BEAM: "bg-beam",
  COLUMN: "bg-column",
  BRACE: "bg-brace",
  MISC: "bg-misc",
};

export default function ItemsTable({ items, summary }: ItemsTableProps) {
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("ALL");
  const [sortKey, setSortKey] = useState<string>("total_tons");
  const [sortDir, setSortDir] = useState<SortDir>("desc");
  const [page, setPage] = useState(0);
  const [collapsedGroups, setCollapsedGroups] = useState<Record<string, boolean>>({});

  const categories = useMemo(
    () => ["ALL", ...Array.from(new Set(items.map((i) => i.category)))],
    [items]
  );

  const handleSort = (key: string) => {
    if (sortKey === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir("desc");
    }
    setPage(0);
  };

  const SortIcon = ({ col }: { col: string }) => (
    <span className="ml-1 text-xs">
      {sortKey === col ? (sortDir === "asc" ? "\u25B2" : "\u25BC") : ""}
    </span>
  );

  const doSort = (a: Record<string, unknown>, b: Record<string, unknown>, key: string, dir: SortDir) => {
    const av = a[key];
    const bv = b[key];
    const cmp = typeof av === "number" && typeof bv === "number" ? av - bv : String(av).localeCompare(String(bv));
    return dir === "asc" ? cmp : -cmp;
  };

  // Filter & sort detail items
  const filteredItems = useMemo(() => {
    let result = items;
    if (categoryFilter !== "ALL") {
      result = result.filter((i) => i.category === categoryFilter);
    }
    if (search) {
      const q = search.toLowerCase();
      result = result.filter(
        (i) =>
          i.designation.toLowerCase().includes(q) ||
          i.grid_location.toLowerCase().includes(q)
      );
    }
    result = [...result].sort((a, b) => doSort(a as unknown as Record<string, unknown>, b as unknown as Record<string, unknown>, sortKey, sortDir));
    return result;
  }, [items, categoryFilter, search, sortKey, sortDir]);

  // Filter & sort summary
  const filteredSummary = useMemo(() => {
    let result = summary;
    if (categoryFilter !== "ALL") {
      result = result.filter((i) => i.category === categoryFilter);
    }
    if (search) {
      const q = search.toLowerCase();
      result = result.filter((i) => i.designation.toLowerCase().includes(q));
    }
    result = [...result].sort((a, b) => doSort(a as unknown as Record<string, unknown>, b as unknown as Record<string, unknown>, sortKey, sortDir));
    return result;
  }, [summary, categoryFilter, search, sortKey, sortDir]);

  // Group summary by category
  const groupedSummary = useMemo(() => {
    const groups: Record<string, { items: typeof filteredSummary; totalTons: number }> = {};
    for (const item of filteredSummary) {
      if (!groups[item.category]) groups[item.category] = { items: [], totalTons: 0 };
      groups[item.category].items.push(item);
      groups[item.category].totalTons += item.total_tons;
    }
    return Object.entries(groups).sort(([, a], [, b]) => b.totalTons - a.totalTons);
  }, [filteredSummary]);

  const toggleGroup = (cat: string) => {
    setCollapsedGroups((prev) => ({ ...prev, [cat]: !prev[cat] }));
  };

  const totalPages = Math.ceil(filteredItems.length / PAGE_SIZE);
  const pagedItems = filteredItems.slice(
    page * PAGE_SIZE,
    (page + 1) * PAGE_SIZE
  );

  // Generate page numbers for pagination
  const pageNumbers = useMemo(() => {
    const pages: (number | "...")[] = [];
    if (totalPages <= 7) {
      for (let i = 0; i < totalPages; i++) pages.push(i);
    } else {
      pages.push(0);
      if (page > 2) pages.push("...");
      for (let i = Math.max(1, page - 1); i <= Math.min(totalPages - 2, page + 1); i++) {
        pages.push(i);
      }
      if (page < totalPages - 3) pages.push("...");
      pages.push(totalPages - 1);
    }
    return pages;
  }, [page, totalPages]);

  const headClass = "cursor-pointer select-none text-xs font-semibold text-muted-foreground hover:text-steel-900 sticky top-0 bg-white/95 backdrop-blur-sm";

  return (
    <div className="bg-white rounded-xl border border-border animate-fade-in animation-fill-both">
      <Tabs defaultValue="summary" className="w-full">
        <div className="flex flex-col sm:flex-row items-start sm:items-center justify-between gap-3 p-4 border-b-2 border-steel-800">
          <div className="flex items-center gap-3">
            <TabsList>
              <TabsTrigger value="summary">Summary</TabsTrigger>
              <TabsTrigger value="detail">Detail</TabsTrigger>
            </TabsList>
            <span className="text-xs text-muted-foreground tabular-nums">
              {filteredItems.length} items
            </span>
          </div>

          <div className="flex items-center gap-2">
            {/* Search with icon */}
            <div className="relative">
              <svg className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-muted-foreground" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
              </svg>
              <input
                placeholder="Search designation..."
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(0);
                }}
                className="h-8 text-sm pl-8 pr-3 w-48 rounded-lg border border-border bg-white focus:outline-none focus:ring-2 focus:ring-steel-600/30 focus:border-steel-600 transition-colors"
              />
            </div>

            {/* Filter pills */}
            <div className="flex gap-1">
              {categories.map((c) => (
                <button
                  key={c}
                  onClick={() => {
                    setCategoryFilter(c);
                    setPage(0);
                  }}
                  className={`px-3 py-1 text-xs rounded-full transition-colors active:scale-[0.98] ${
                    categoryFilter === c
                      ? "bg-steel-800 text-white"
                      : "border border-border text-muted-foreground hover:bg-muted"
                  }`}
                >
                  {c}
                </button>
              ))}
            </div>
          </div>
        </div>

        <TabsContent value="summary" className="m-0">
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow className="border-b-2 border-steel-800">
                  {[
                    { key: "designation", label: "Designation" },
                    { key: "family", label: "Family" },
                    { key: "category", label: "Category" },
                    { key: "count", label: "Count" },
                    { key: "total_length_ft", label: "Total Length (ft)" },
                    { key: "weight_plf", label: "Weight (plf)" },
                    { key: "total_lbs", label: "Total (lbs)" },
                    { key: "total_tons", label: "Total (tons)" },
                  ].map((col) => (
                    <TableHead
                      key={col.key}
                      className={headClass}
                      onClick={() => handleSort(col.key)}
                    >
                      {col.label}
                      <SortIcon col={col.key} />
                    </TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {groupedSummary.map(([cat, group]) => (
                  <>
                    {/* Category group header */}
                    <TableRow
                      key={`group-${cat}`}
                      className="bg-muted/50 cursor-pointer hover:bg-muted transition-colors"
                      onClick={() => toggleGroup(cat)}
                    >
                      <TableCell colSpan={8} className="py-2">
                        <div className="flex items-center gap-2">
                          <svg
                            className={`w-4 h-4 text-muted-foreground transition-transform duration-200 ${collapsedGroups[cat] ? "" : "rotate-90"}`}
                            fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}
                          >
                            <path strokeLinecap="round" strokeLinejoin="round" d="M9 5l7 7-7 7" />
                          </svg>
                          <span className={`w-2.5 h-2.5 rounded-full ${CATEGORY_DOT[cat] || "bg-misc"}`} />
                          <span className="font-semibold text-sm text-steel-900">{cat}</span>
                          <span className="text-xs text-muted-foreground">
                            {group.items.length} designations &middot; {formatTons(group.totalTons)} tons
                          </span>
                        </div>
                      </TableCell>
                    </TableRow>
                    {/* Group items */}
                    {!collapsedGroups[cat] && group.items.map((row, i) => (
                      <TableRow
                        key={`${cat}-${i}`}
                        className={`tabular-nums hover:bg-steel-50 transition-colors ${i % 2 === 1 ? "bg-muted/30" : ""}`}
                      >
                        <TableCell className="font-medium">{row.designation}</TableCell>
                        <TableCell>{row.family}</TableCell>
                        <TableCell>
                          <span className="flex items-center gap-1.5">
                            <span className={`w-2 h-2 rounded-full ${CATEGORY_DOT[row.category] || "bg-misc"}`} />
                            {row.category}
                          </span>
                        </TableCell>
                        <TableCell>{row.count}</TableCell>
                        <TableCell>{formatFeet(row.total_length_ft)}</TableCell>
                        <TableCell>{formatLbs(row.weight_plf)}</TableCell>
                        <TableCell>{formatLbs(row.total_lbs)}</TableCell>
                        <TableCell className="font-semibold text-steel-900">{formatTons(row.total_tons)}</TableCell>
                      </TableRow>
                    ))}
                  </>
                ))}
              </TableBody>
            </Table>
          </div>
        </TabsContent>

        <TabsContent value="detail" className="m-0">
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow className="border-b-2 border-steel-800">
                  {[
                    { key: "designation", label: "Designation" },
                    { key: "family", label: "Family" },
                    { key: "category", label: "Category" },
                    { key: "length_ft", label: "Length (ft)" },
                    { key: "weight_plf", label: "Weight (plf)" },
                    { key: "total_lbs", label: "Total (lbs)" },
                    { key: "total_tons", label: "Total (tons)" },
                    { key: "page_num", label: "Page" },
                    { key: "grid_location", label: "Grid" },
                    { key: "count", label: "Qty" },
                  ].map((col) => (
                    <TableHead
                      key={col.key}
                      className={headClass}
                      onClick={() => handleSort(col.key)}
                    >
                      {col.label}
                      <SortIcon col={col.key} />
                    </TableHead>
                  ))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {pagedItems.map((row, i) => (
                  <TableRow
                    key={i}
                    className={`tabular-nums hover:bg-steel-50 transition-colors ${i % 2 === 1 ? "bg-muted/30" : ""}`}
                  >
                    <TableCell className="font-medium">{row.designation}</TableCell>
                    <TableCell>{row.family}</TableCell>
                    <TableCell>
                      <span className="flex items-center gap-1.5">
                        <span className={`w-2 h-2 rounded-full ${CATEGORY_DOT[row.category] || "bg-misc"}`} />
                        {row.category}
                      </span>
                    </TableCell>
                    <TableCell>{formatFeet(row.length_ft)}</TableCell>
                    <TableCell>{formatLbs(row.weight_plf)}</TableCell>
                    <TableCell>{formatLbs(row.total_lbs)}</TableCell>
                    <TableCell className="font-semibold text-steel-900">{formatTons(row.total_tons)}</TableCell>
                    <TableCell>{row.page_num}</TableCell>
                    <TableCell>{row.grid_location}</TableCell>
                    <TableCell>{row.count}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>

          {totalPages > 1 && (
            <div className="flex items-center justify-between px-4 py-3 border-t border-border">
              <span className="text-sm text-muted-foreground tabular-nums">
                Showing {page * PAGE_SIZE + 1}-
                {Math.min((page + 1) * PAGE_SIZE, filteredItems.length)} of{" "}
                {filteredItems.length}
              </span>
              <div className="flex gap-1">
                <Button
                  variant="outline"
                  size="sm"
                  disabled={page === 0}
                  onClick={() => setPage((p) => p - 1)}
                  className="active:scale-[0.98]"
                >
                  Previous
                </Button>
                {pageNumbers.map((p, idx) =>
                  p === "..." ? (
                    <span key={`ellipsis-${idx}`} className="px-2 py-1 text-sm text-muted-foreground">...</span>
                  ) : (
                    <Button
                      key={p}
                      variant={page === p ? "default" : "outline"}
                      size="sm"
                      onClick={() => setPage(p)}
                      className={`min-w-[2rem] active:scale-[0.98] ${page === p ? "bg-steel-800 text-white" : ""}`}
                    >
                      {p + 1}
                    </Button>
                  )
                )}
                <Button
                  variant="outline"
                  size="sm"
                  disabled={page >= totalPages - 1}
                  onClick={() => setPage((p) => p + 1)}
                  className="active:scale-[0.98]"
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </TabsContent>
      </Tabs>
    </div>
  );
}
