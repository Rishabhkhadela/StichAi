import { it, expect } from "vitest";
import { apiTarget } from "../src/target";
const origin = "http://api:8000";
it("preserves query data only at the configured API host", () =>
  expect(
    apiTarget(origin, "/api/v1/projects", "?next=https://other.invalid")
      ?.origin,
  ).toBe(origin));
it.each([
  "//other.invalid",
  "/api/v1/../x",
  "/api/v1/%2f",
  "/api/v1/https://other.invalid",
  "/api/v1/x\\y",
  "/api/v1//other.invalid",
])("rejects invalid routes %s", (path) =>
  expect(apiTarget(origin, path, "")).toBeUndefined(),
);
it.each(["https://user@api.test", "file:///tmp", "https://api.test/path"])(
  "rejects invalid backend origins %s",
  (base) => expect(apiTarget(base, "/api/v1/jobs", "")).toBeUndefined(),
);
