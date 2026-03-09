import { formatTons, formatLbs, formatNumber, formatFeet, formatPercent } from "@/lib/formatters";

describe("formatTons", () => {
  it("formats with 2 decimal places", () => {
    expect(formatTons(383.03)).toBe("383.03");
  });

  it("formats zero", () => {
    expect(formatTons(0)).toBe("0.00");
  });

  it("adds thousands separator", () => {
    expect(formatTons(1234.56)).toBe("1,234.56");
  });
});

describe("formatLbs", () => {
  it("formats without decimals", () => {
    expect(formatLbs(78894)).toBe("78,894");
  });

  it("rounds to integer", () => {
    expect(formatLbs(341.5)).toBe("342");
  });
});

describe("formatNumber", () => {
  it("formats integer with separator", () => {
    expect(formatNumber(1000)).toBe("1,000");
  });
});

describe("formatFeet", () => {
  it("formats with 1-2 decimals", () => {
    expect(formatFeet(15.5)).toBe("15.5");
  });

  it("formats precise values", () => {
    expect(formatFeet(25.75)).toBe("25.75");
  });
});

describe("formatPercent", () => {
  it("formats as percentage", () => {
    expect(formatPercent(0.956)).toBe("95.6%");
  });
});
