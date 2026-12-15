import { describe, it, expect, vi, afterEach } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import {
  check,
  defaults,
  numeric,
  terminal,
  retryable,
  allowed,
  canDST,
  explain,
  type Job,
} from "../src/domain";
import { Status, GridDetails } from "../src/studio";
import { Player, seek, useView } from "../src/viewer";
import { Playback, visible, type Scene } from "../../simulator/playback";
import { readFileSync } from "node:fs";
import { download, request } from "../src/api";
afterEach(cleanup);
const j = {
  state: "SUCCEEDED",
  quality: "SUPPORTED",
  machine: "EXPORTED",
} as Job;
const scene: Scene = JSON.parse(readFileSync("tests/repeated.json", "utf8"));
const opts = {
  top: true,
  under: false,
  jumps: false,
  mode: "Technical",
  coverage: false,
};
describe("Design and artifacts", () => {
  it("accepts defaults", () => expect(check(defaults)).toBe(""));
  for (const [key, [label, , min, max]] of Object.entries(numeric))
    it("bounds " + key, () => {
      for (const n of [min - 1, max + 1, NaN, Infinity])
        expect(check({ ...defaults, [key]: n })).toContain(label);
    });
  it("requires whole thread count", () =>
    expect(check({ ...defaults, max_colors: 1.5 })).toBeTruthy());
  it.each([
    "../foo.png",
    "a/b.stai",
    "bad.exe",
    "a.dst.html?",
    "<svg>.svg",
    "file.png\n",
  ])("denies %s", (n) => expect(allowed(n)).toBe(false));
  it("blocks requests without a session", async () => {
    const spy = vi.fn();
    window.addEventListener("expired", spy, { once: true });
    await expect(request("workspaces")).rejects.toThrow("sign in");
    expect(spy).toHaveBeenCalledOnce();
  });
  it("rejects unavailable DST before fetching", async () =>
    await expect(
      download(
        { name: "design.dst" } as Parameters<typeof download>[0],
        { ...j, machine: "REJECTED" } as Job,
      ),
    ).rejects.toThrow("unavailable"));
  it("maps actionable errors", () => {
    expect(explain("quantization")).toContain("grid");
    expect(explain("STORAGE_UNAVAILABLE")).toContain("Retry");
  });
  it("limits retries", () => {
    for (const number of [1, 2, 3])
      expect(
        retryable({
          ...j,
          state: "FAILED",
          number,
          error: "STORAGE_UNAVAILABLE",
        } as Job),
      ).toBe(number < 3);
    expect(retryable(j)).toBe(false);
  });
  it.each([
    "CANCELLED",
    "FAILED",
    "SUCCEEDED",
    "QUEUED",
    "RUNNING",
    "CANCEL_REQUESTED",
  ])("polling %s", (s) =>
    expect(terminal(s)).toBe(["CANCELLED", "FAILED", "SUCCEEDED"].includes(s)),
  );
  it.each(["SUPPORTED", "REVIEW", "UNSUPPORTED"])(
    "separates quality from export %s",
    (quality) => {
      const x = { ...j, quality } as Job;
      render(<Status j={x} />);
      expect(screen.getByRole("status").textContent?.toUpperCase()).toContain(
        quality,
      );
      expect(canDST(x)).toBe(quality === "SUPPORTED");
    },
  );
});
describe("Playback", () => {
  it("keeps repeated blocks distinct", () => {
    seek(0);
    render(<Player scene={scene} />);
    expect(scene.blocks[0].rgb).toEqual(scene.blocks[2].rgb);
    fireEvent.click(screen.getByLabelText("Thread block 3"));
    expect(useView.getState().n).toBe(scene.blocks[2].start);
    fireEvent.click(screen.getByLabelText("Previous stitch event"));
    expect(useView.getState().n).toBe(scene.blocks[2].start - 1);
  });
  it("retains unknown roles", () => {
    expect(visible({ ...scene.events[0], role: undefined }, opts)).toBe(true);
    expect(visible({ ...scene.events[0], role: "UNDERLAY" }, opts)).toBe(false);
  });
  it("never sews travel and resets on reverse", () => {
    const stroke = vi.fn(),
      clearRect = vi.fn(),
      canvas = {
        width: 500,
        height: 300,
        getContext: () => ({
          stroke,
          clearRect,
          beginPath: vi.fn(),
          moveTo: vi.fn(),
          lineTo: vi.fn(),
        }),
      } as unknown as HTMLCanvasElement;
    const sim = new Playback(
      canvas,
      {
        ...scene,
        events: ["JUMP", "STITCH", "END"].map((op) => ({
          ...scene.events[0],
          op,
          role: undefined,
        })),
      },
      opts,
    );
    sim.seek(1);
    expect(stroke).not.toHaveBeenCalled();
    sim.seek(3);
    sim.seek(3);
    expect(stroke).toHaveBeenCalledOnce();
    expect([...sim.prefix]).toEqual([0, 0, 1, 1]);
    sim.seek(0);
    expect(clearRect).toHaveBeenCalledTimes(2);
    expect(sim.grid.size).toBeGreaterThan(0);
    sim.dispose();
    expect(sim.grid.size).toBe(0);
    expect(sim.prefix.byteLength).toBe(0);
  });
});

it("explains grid diagnostics and distinguishes the two rasters", () => {
  render(
    <GridDetails
      data={{
        preprocessing: "Corrected edge",
        profile: "generic-dst-1",
        grid: "Constrained search",
        adjustments: 2,
      }}
      source="blob:original"
      processed="blob:processed"
    />,
  );
  expect(screen.getByText(/2 adjusted points/)).toBeTruthy();
  expect(screen.getByText(/Physical approval pending/)).toBeTruthy();
  expect(screen.getByAltText("Processed artwork").getAttribute("src")).toBe(
    "blob:processed",
  );
  expect(screen.getByAltText("Original artwork").getAttribute("src")).toBe(
    "blob:original",
  );
});

it("keeps all three ordered thread passes and releases seek state", () => {
  const stroke = vi.fn(),
    beginPath = vi.fn();
  const canvas = {
    width: 300,
    height: 200,
    getContext: () => ({
      clearRect: vi.fn(),
      beginPath,
      moveTo: vi.fn(),
      lineTo: vi.fn(),
      stroke,
    }),
  } as unknown as HTMLCanvasElement;
  const sim = new Playback(canvas, scene, {
    ...opts,
    top: true,
    under: true,
    mode: "Thread",
  });
  sim.seek(scene.events.length);
  expect(stroke).toHaveBeenCalledTimes(
    3 * scene.events.filter((e) => e.op === "STITCH").length,
  );
  expect(beginPath).toHaveBeenCalledTimes(
    2 * scene.events.filter((e) => e.op === "STITCH").length,
  );
  sim.dispose();
  expect(sim.grid.size).toBe(0);
  expect(sim.prefix.byteLength).toBe(0);
});

it("drops disposed scene references without mutating the caller", () => {
  const canvas = {
    width: 300, height: 200, getContext: () => ({ clearRect: vi.fn() }),
  } as unknown as HTMLCanvasElement;
  const sim = new Playback(canvas, scene, opts);
  const count = scene.events.length;
  sim.dispose();
  sim.dispose();
  expect(sim.scene.events).toHaveLength(0);
  expect(sim.scene.blocks).toHaveLength(0);
  expect(scene.events).toHaveLength(count);
  expect(count).toBeGreaterThan(0);
});

it("releases every bitmap backing store when a large scene closes", () => {
  const ctx = {
    clearRect: vi.fn(), drawImage: vi.fn(), beginPath: vi.fn(),
    moveTo: vi.fn(), lineTo: vi.fn(), stroke: vi.fn(),
  };
  const mock = vi.spyOn(HTMLCanvasElement.prototype, "getContext")
    .mockImplementation(() => ctx as unknown as CanvasRenderingContext2D);
  try {
    const canvas = document.createElement("canvas");
    const event = scene.events.find((e) => e.op === "STITCH")!;
    const sim = new Playback(canvas, { ...scene, events: Array(5000).fill(event) }, opts);
    sim.seek(5000);
    const bitmaps = mock.mock.instances.filter((b): b is HTMLCanvasElement => b instanceof HTMLCanvasElement && b !== canvas);
    expect(bitmaps.length).toBe(2);
    sim.dispose();
    for (const bitmap of bitmaps) {
      expect(bitmap.width).toBe(0);
      expect(bitmap.height).toBe(0);
    }
    expect(sim.hit(0, 0)).toBe(-1);
  } finally {
    mock.mockRestore();
  }
});

it("restores the quarter checkpoint without replaying earlier stitches", () => {
  const ctx = {
    clearRect: vi.fn(), drawImage: vi.fn(), beginPath: vi.fn(),
    moveTo: vi.fn(), lineTo: vi.fn(), stroke: vi.fn(),
  };
  const mock = vi.spyOn(HTMLCanvasElement.prototype, "getContext")
    .mockImplementation(() => ctx as unknown as CanvasRenderingContext2D);
  try {
    const event = scene.events.find((e) => e.op === "STITCH")!;
    const sim = new Playback(document.createElement("canvas"),
      { ...scene, events: Array(20000).fill(event) }, opts);
    sim.seek(20000);
    ctx.stroke.mockClear();
    ctx.drawImage.mockClear();
    sim.seek(5000);
    expect(ctx.drawImage).toHaveBeenCalledTimes(1);
    expect(ctx.stroke).not.toHaveBeenCalled();
    sim.dispose();
  } finally {
    mock.mockRestore();
  }
});

it("releases every checkpoint after repeated forward and backward seeks", () => {
  const ctx = {
    clearRect: vi.fn(), drawImage: vi.fn(), beginPath: vi.fn(),
    moveTo: vi.fn(), lineTo: vi.fn(), stroke: vi.fn(),
  };
  const mock = vi.spyOn(HTMLCanvasElement.prototype, "getContext")
    .mockImplementation(() => ctx as unknown as CanvasRenderingContext2D);
  try {
    const event = scene.events.find((e) => e.op === "STITCH")!;
    const canvas = document.createElement("canvas");
    for (let cycle = 0; cycle < 3; cycle++) {
      const sim = new Playback(canvas, { ...scene, events: Array(5000).fill(event) }, opts);
      for (const n of [5000, 2500, 4800, 0, 5000]) sim.seek(n);
      sim.dispose();
      const buffers = mock.mock.instances.filter((b): b is HTMLCanvasElement => b instanceof HTMLCanvasElement && b !== canvas);
      expect(buffers.length).toBeGreaterThan(0);
      expect(buffers.every(b => b.width === 0 && b.height === 0)).toBe(true);
    }
  } finally {
    mock.mockRestore();
  }
});
