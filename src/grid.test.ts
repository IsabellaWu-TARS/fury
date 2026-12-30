import { describe, expect, it } from "vitest";
import { allCells, cellCenter, extractCells, parseCell } from "./grid";

describe("grid", () => {
  it("labels A1 through H8", () => {
    const cells = allCells();
    expect(cells).toHaveLength(64);
    expect(cells[0]).toBe("A1");
    expect(cells[63]).toBe("H8");
  });

  it("maps cells to screen centers", () => {
    const a1 = cellCenter("A1");
    expect(a1.x).toBeGreaterThan(0);
    expect(a1.y).toBeGreaterThan(0);
    const c4 = cellCenter("C4");
    expect(c4.x).toBeGreaterThan(480);
    expect(c4.x).toBeLessThan(720);
    expect(parseCell("d4")).toEqual({ col: 3, row: 3 });
    expect(extractCells("Drag from C4 to E6")).toEqual(["C4", "E6"]);
  });
});
