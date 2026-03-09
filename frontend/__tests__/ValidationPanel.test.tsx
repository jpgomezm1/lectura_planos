import { render, screen } from "@testing-library/react";
import ValidationPanel from "@/components/results/ValidationPanel";
import type { ValidationIssue } from "@/types/takeoff";

const issues: ValidationIssue[] = [
  { severity: "ERROR", message: "Missing weight for PL1X12", page_num: 3, element: "PL1X12" },
  { severity: "WARNING", message: "Short beam detected", page_num: 5, element: "W14X22" },
  { severity: "WARNING", message: "Length outlier", page_num: null, element: null },
  { severity: "INFO", message: "Total tonnage within range", page_num: null, element: null },
];

describe("ValidationPanel", () => {
  it("groups issues by severity", () => {
    render(<ValidationPanel issues={issues} />);
    expect(screen.getByText("ERROR (1)")).toBeInTheDocument();
    expect(screen.getByText("WARNING (2)")).toBeInTheDocument();
    expect(screen.getByText("INFO (1)")).toBeInTheDocument();
  });

  it("shows severity badges with counts", () => {
    render(<ValidationPanel issues={issues} />);
    expect(screen.getByText("1 errors")).toBeInTheDocument();
    expect(screen.getByText("2 warnings")).toBeInTheDocument();
    expect(screen.getByText("1 info")).toBeInTheDocument();
  });

  it("displays issue messages", () => {
    render(<ValidationPanel issues={issues} />);
    expect(screen.getByText("Missing weight for PL1X12")).toBeInTheDocument();
    expect(screen.getByText("Short beam detected")).toBeInTheDocument();
  });
});
