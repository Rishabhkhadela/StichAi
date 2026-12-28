import { z } from "zod";
import type { components } from "./contract";
export type S = components["schemas"];
export type W = S["Workspace"];
export type P = S["Project"];
export type Job = S["Job"];
export type HistoryRow = S["History"];
export type Version = S["Version"];
export type FileRow = S["Artifact"];
export type Region = {
  region: string;
  strategy: string;
  reason: string;
  status: string;
  partition?: {
    verified: boolean;
    cells: { id: string; candidate: string; area: number }[];
  };
  coverage?: number;
  residual?: number;
  tip?: { below_minimum_mm2: number };
  features?: { vertices: number; holes: number; branches: number | null };
  issues: { message: string }[];
};
export type Report = S["Results"] & {
  regions: Region[];
  stitches: number;
  diagnostics?: {
    preprocessing: string;
    grid: string;
    adjustments: number;
    profile: string;
    trims?: { at: number[]; reason: string }[];
  };
};
export const numeric = {
  width_mm: ["Design width", "mm", 1, 400, 30],
  max_colors: ["Thread colors", "max", 1, 16, 8],
  merge_delta: ["Merge distance", "ΔE", 0, 10, 0],
  running_max_mm: ["Auto running limit", "mm", 0.5, 1, 0.9],
  satin_max_mm: ["Auto satin limit", "mm", 1, 7, 6],
  running_length: ["Running length", "mm", 0.5, 4, 2.5],
  satin_spacing: ["Satin spacing", "mm", 0.3, 0.8, 0.4],
  tatami_angle: ["Fill angle", "°", 0, 179.99, 0],
  compensation_mm: ["Pull compensation", "mm", 0, 1, 0],
  hoop_width: ["Hoop width", "mm", 1, 500, 100],
  hoop_height: ["Hoop height", "mm", 1, 500, 100],
  size: ["Preview size", "px", 128, 1024, 384],
} as const;
// The server leaves these out of a saved version while they are unused.
type Unused =
  | "interpretation"
  | "controller"
  | "artwork"
  | "crop"
  | "exclude"
  | "cloth_rgb"
  | "surroundings_rgb"
  | "areas"
  | "shades"
  | "object_revisions";
export type Design = Omit<S["Design"], Unused> &
  Partial<Pick<S["Design"], Unused>>;
export const defaults: Design = {
  schema_version: 1,
  width_mm: 30,
  max_colors: 8,
  merge_delta: 0,
  bounds: "artwork",
  strategy: "auto",
  running_max_mm: 0.9,
  satin_max_mm: 6,
  running_length: 2.5,
  satin_spacing: 0.4,
  tatami_angle: 0,
  underlays: ["NONE"],
  compensation_mm: 0,
  optimized: true,
  machine: "strict-dst",
  hoop_width: 100,
  hoop_height: 100,
  size: 384,
  fabric: "linen",
  interpretation: "auto",
};
export const readings = {
  auto: "Automatic",
  objects: "Objects and layers",
  regions: "Color regions",
} as const;
// Object edits hold for one reading of the artwork only.
export const sameReading = (a: Design, b: Design) =>
  (
    [
      "width_mm",
      "artwork",
      "crop",
      "exclude",
      "cloth_rgb",
      "surroundings_rgb",
      "shades",
    ] as const
  ).every(
    (k) => JSON.stringify(a[k] ?? null) === JSON.stringify(b[k] ?? null),
  ) && JSON.stringify(a.areas || []) === JSON.stringify(b.areas || []);
export type Rgb = [number, number, number];
export const toHex = (c: readonly number[]) =>
  "#" + c.map((v) => v.toString(16).padStart(2, "0")).join("");
export const fromHex = (t: string) =>
  [1, 3, 5].map((i) => parseInt(t.slice(i, i + 2), 16)) as Rgb;
export function check(d: Design) {
  for (const key of Object.keys(numeric) as (keyof typeof numeric)[]) {
    const [label, , min, max] = numeric[key];
    if (
      !z.number().min(min).max(max).safeParse(d[key]).success ||
      (["size", "max_colors"].includes(key) && !Number.isInteger(d[key]))
    )
      return label + " must be between " + min + " and " + max + ".";
  }
  return "";
}
export const terminal = (s: string) =>
  ["SUCCEEDED", "FAILED", "CANCELLED"].includes(s);
export const retryable = (j: Job) =>
  j.state === "FAILED" &&
  j.number < 3 &&
  ["STORAGE_UNAVAILABLE", "WORKER_INTERRUPTED", "PROCESSING_TIMEOUT"].includes(
    j.error || "",
  );
export const canDST = (j: Job) =>
  j.state === "SUCCEEDED" &&
  j.quality === "SUPPORTED" &&
  j.machine === "EXPORTED";
export const pretty = (s: string) =>
  s
    .replaceAll("_", " ")
    .toLowerCase()
    .replace(/^./, (x) => x.toUpperCase());
export const date = (s: string) =>
  new Date(s).toLocaleString("en", {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
export function explain(code: string) {
  if (/logical trim/i.test(code))
    return "The strict DST profile cannot safely encode the required thread trim.";
  if (/quantized|quantization/i.test(code))
    return "Rounding to the machine grid failed geometry validation. A stitch may cross a boundary or hole.";
  if (/hoop exceeded/i.test(code))
    return "The design extends outside the usable hoop. Check the design and hoop dimensions.";
  return (
    (
      {
        INVALID_IMAGE: "Choose an intact PNG or JPEG file.",
        UPLOAD_TOO_LARGE: "This file exceeds the upload limit.",
        IMAGE_DIMENSIONS_EXCEEDED:
          "The decoded artwork exceeds the pixel limit.",
        STORAGE_UNAVAILABLE:
          "Private storage is unavailable. Retry when the service recovers.",
        RESOURCE_LIMIT_EXCEEDED:
          "A resource limit was reached. Try a simpler, cleaner image.",
        EXPORT_NOT_ELIGIBLE:
          "This design does not qualify for ordinary DST export.",
        ARTIFACT_INTEGRITY: "The file failed verification. Download stopped.",
        NETWORK: "Could not reach StitchAI. Check the connection and retry.",
        QUEUE_UNAVAILABLE:
          "The queue is unavailable. Retry when it reconnects.",
        QUEUE_FULL:
          "You have as many waiting jobs as allowed. Wait until one has started, or cancel one.",
        SERVICE_BUSY:
          "Too many jobs are waiting in the whole service. Nothing was lost. Please try again in a minute.",
        JOB_ALREADY_ACTIVE: "Cancel active jobs before archiving.",
        ACCESS_DENIED: "Your workspace role does not allow this action.",
        INVALID_CONFIGURATION: "Review the fields and their limits.",
        RATE_LIMITED: "Too many requests. Please wait a minute.",
        CHOOSE_ONE_ARTWORK:
          "The picture shows several artworks. Enter the number of one of them under Artwork in the picture.",
        CLOTH_COLOR_NOT_FOUND:
          "The picture has no area with the color you named as cloth or surroundings. Pick the color from the picture itself.",
        UNSUPPORTED_GEOMETRY:
          "This artwork cannot be read as drawn. Try Objects and layers, or a cleaner picture.",
        STALE_REGION_SELECTION:
          "The saved edits belong to another reading of this artwork.",
        EDITS_NEED_SAME_READING:
          "Object edits belong to one size, crop and cloth color. Start a new version for the changed one.",
        VERSION_CHANGED: "This version changed meanwhile. Reload the page.",
        NOT_AN_OBJECT_VERSION:
          "This version was read as color regions. Choose Objects and layers first.",
        PROPOSAL_NOT_FOUND:
          "This change is no longer offered for this version.",
        INVALID_OBJECT_EDIT: "This edit does not work for this object.",
        APPROVAL_REQUIRED:
          "An owner or admin must approve the changed artwork before its machine files open.",
        EXPERIMENTAL_DISABLED:
          "Machine test files are turned off in this installation.",
        EXPERIMENTAL_NOT_ACKNOWLEDGED:
          "Confirm first that this is an unverified machine test.",
        PROCESSING_TIMEOUT:
          "The design took longer than allowed and was stopped. Nothing was lost. Retry, or use a simpler picture.",
        WORKER_INTERRUPTED:
          "The computer that made the stitches stopped unexpectedly. The artwork is safe. Retry the job.",
        JOB_CANCELLED: "You cancelled this job.",
        INTERNAL_ERROR:
          "An unexpected error stopped this job. Its number helps support to find the cause.",
        ENGINE_VERSION_MISMATCH:
          "This version belongs to an older engine. Save it again to use the current one.",
      } as Record<string, string>
    )[code] || pretty(code)
  );
}
export const allowed = (name: string) =>
  /^[a-z0-9_-]+\.(png|svg|json|html|csv|stai|dst)$/i.test(name) ||
  /^experimental-[a-z0-9-]+\.zip$/.test(name);
