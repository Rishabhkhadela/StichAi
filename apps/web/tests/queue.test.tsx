import { describe, expect, it } from "vitest";
import { explain, pretty } from "../src/domain";

describe("a full queue", () => {
  it("says whose queue is full and what helps", () => {
    const mine = explain("QUEUE_FULL");
    const everyone = explain("SERVICE_BUSY");
    expect(mine).toMatch(/cancel one/);
    expect(everyone).toMatch(/whole service.*try again/);
    // Neither may fall back to the bare name of the code.
    expect(mine).not.toBe(pretty("QUEUE_FULL"));
    expect(everyone).not.toBe(pretty("SERVICE_BUSY"));
  });
});
