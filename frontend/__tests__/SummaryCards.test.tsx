import { render, screen } from "@testing-library/react";
import SummaryCards from "@/components/results/SummaryCards";
import type { JobMeta } from "@/types/takeoff";

const meta: JobMeta = {
  total_items: 987,
  total_tons: 383.03,
  total_lbs: 766064,
  unique_designations: 15,
  pages_processed: 12,
};

describe("SummaryCards", () => {
  it("renders all four cards", () => {
    render(<SummaryCards meta={meta} />);
    expect(screen.getByText("Total Tonnage")).toBeInTheDocument();
    expect(screen.getByText("Total Items")).toBeInTheDocument();
    expect(screen.getByText("Unique Designations")).toBeInTheDocument();
    expect(screen.getByText("Pages Processed")).toBeInTheDocument();
  });

  it("displays formatted numbers", () => {
    render(<SummaryCards meta={meta} />);
    expect(screen.getByText("383.03")).toBeInTheDocument();
    expect(screen.getByText("987")).toBeInTheDocument();
    expect(screen.getByText("15")).toBeInTheDocument();
    expect(screen.getByText("12")).toBeInTheDocument();
  });
});
