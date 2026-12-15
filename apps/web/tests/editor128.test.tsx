import { describe, it, expect } from "vitest";
import { guidance, inspectPoint, regionAt, hex } from "../../local/editor.js";
describe("Region inspector", () => {
  it("maps inspection pixels to physical y-up positions across zoom", () => {
    expect(inspectPoint(30, 10, 2, 10, 30)).toEqual([10, 10]);
    expect(inspectPoint(50, -10, 4, 10, 30)).toEqual([10, 10]);
  });
  it("does not change ownership while hiding an overlapping preview", () => {
    const ids = ["a", "b"];
    expect(regionAt(ids, new Set([0]), () => true)).toBe(1);
    expect(regionAt(ids, new Set([0, 1]), () => true)).toBe(-1);
    expect(ids).toEqual(["a", "b"]);
  });
  it("leaves holes unselected", () =>
    expect(regionAt([1], new Set(), () => false)).toBe(-1));
  it("keeps zero RGB components", () =>
    expect(hex([1, 0, 255])).toBe("#0100ff"));
  it.each([
    ["usable hoop exceeded", "hoop"],
    ["quantized stitch", "rounding"],
    ["logical trim", "cut"],
  ])("explains %s", (reason, word) => {
    expect(
      guidance({ quality: "SUPPORTED", reason, diagnostics: { trims: [{}] } }),
    ).toContain(word);
  });
});
