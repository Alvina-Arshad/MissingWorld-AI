import { describe, expect, it } from "vitest";
import { apportion, pct } from "./format";

describe("apportion", () => {
  it("preserves the total exactly", () => {
    expect(apportion([196, 4, 800], 1000)).toEqual([196, 4, 800]);
    const a = apportion([196, 4, 800], 250);
    expect(a.reduce((x, y) => x + y, 0)).toBe(250);
  });
  it("never assigns cells to empty categories", () => {
    expect(apportion([0, 5, 0], 10)).toEqual([0, 10, 0]);
    expect(apportion([0, 0], 10)).toEqual([0, 0]);
  });
  it("keeps tiny non-zero categories visible when they round up", () => {
    const a = apportion([1, 999], 100);
    expect(a[0] + a[1]).toBe(100);
  });
});

describe("pct", () => {
  it("formats and handles nulls", () => {
    expect(pct(0.755)).toBe("75.5%");
    expect(pct(null)).toBe("—");
  });
});
