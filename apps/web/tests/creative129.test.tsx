import { it, expect } from "vitest";
import { approved, status } from "../../local/workflow.js";
it("requires an exact artwork version even when pixels repeat", () => {
  const d = { action: "approve", concept: "a", hash: "123" };
  expect(approved({ id: "b", hash: "123" }, d)).toBe(false);
  expect(approved({ id: "a", hash: "124" }, d)).toBe(false);
  expect(approved({ id: "a", hash: "123" }, d)).toBe(true);
  expect(approved({ id: "a", hash: "123" }, { ...d, action: "review" })).toBe(
    false,
  );
});
it("separates publication from strict export", () => {
  expect(status({ status: "done", result: '{"machine":"REJECTED"}' })).toBe(
    "Embroidery review",
  );
  expect(status({ status: "done", result: '{"machine":"EXPORTED"}' })).toBe(
    "Export validated",
  );
  expect(status({ status: "failed" })).toBe("failed");
});
