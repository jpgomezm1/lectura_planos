import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import ItemsTable from "@/components/results/ItemsTable";
import type { SteelItem, SummaryEntry } from "@/types/takeoff";

const items: SteelItem[] = [
  {
    designation: "W14X22",
    family: "W",
    category: "BEAM",
    length_ft: 15.5,
    weight_plf: 22,
    total_lbs: 341,
    total_tons: 0.17,
    page_num: 5,
    grid_location: "A1",
    count: 1,
  },
  {
    designation: "W24X55",
    family: "W",
    category: "COLUMN",
    length_ft: 25,
    weight_plf: 55,
    total_lbs: 1375,
    total_tons: 0.69,
    page_num: 3,
    grid_location: "B2",
    count: 1,
  },
];

const summary: SummaryEntry[] = [
  {
    designation: "W14X22",
    family: "W",
    category: "BEAM",
    count: 1,
    total_length_ft: 15.5,
    weight_plf: 22,
    total_lbs: 341,
    total_tons: 0.17,
  },
  {
    designation: "W24X55",
    family: "W",
    category: "COLUMN",
    count: 1,
    total_length_ft: 25,
    weight_plf: 55,
    total_lbs: 1375,
    total_tons: 0.69,
  },
];

describe("ItemsTable", () => {
  it("renders summary tab with designations", () => {
    render(<ItemsTable items={items} summary={summary} />);
    expect(screen.getByText("W14X22")).toBeInTheDocument();
    expect(screen.getByText("W24X55")).toBeInTheDocument();
  });

  it("filters by search", async () => {
    const user = userEvent.setup();
    render(<ItemsTable items={items} summary={summary} />);

    const input = screen.getByPlaceholderText("Search designation...");
    await user.type(input, "W24");

    expect(screen.getByText("W24X55")).toBeInTheDocument();
    expect(screen.queryByText("W14X22")).not.toBeInTheDocument();
  });

  it("filters by category", async () => {
    const user = userEvent.setup();
    render(<ItemsTable items={items} summary={summary} />);

    const select = screen.getByRole("combobox");
    await user.selectOptions(select, "COLUMN");

    expect(screen.getByText("W24X55")).toBeInTheDocument();
    expect(screen.queryByText("W14X22")).not.toBeInTheDocument();
  });
});
