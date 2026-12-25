import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import {
  allowed,
  defaults,
  explain,
  sameReading,
  type FileRow,
  type Job,
} from "../src/domain";
import {
  LayerRow,
  MachineRows,
  Offer,
  facts,
  fits,
  place,
  type Layer,
  type ObjectReport,
} from "../src/objects";
import { download } from "../src/api";
import { Tone } from "../src/workspace";
afterEach(cleanup);
const button = (name: RegExp) =>
  screen.getByRole("button", { name }) as HTMLButtonElement;
const offer = {
  key: "grow_marks",
  title: "Enlarge 2 marks of ink-3",
  reason: "They are smaller than one stitch.",
  visible_change: "each mark becomes a short line",
  details: [
    {
      at_mm: [1, 2] as [number, number],
      from_mm: [0.4, 0.2] as [number, number],
      to_mm: [0.8, 0.4] as [number, number],
      edits: [0],
    },
    { at_mm: [3, 4] as [number, number], from_mm: 0.4, to_mm: 0.9, edits: [1] },
  ],
};
describe("Visible changes", () => {
  it("needs an explicit yes and sends only the chosen places", () => {
    const accept = vi.fn();
    render(
      <Offer
        p={offer}
        names={(t) => t.replace("ink-3", "T1")}
        busy={false}
        accept={accept}
      />,
    );
    expect(screen.getByText("Enlarge 2 marks of T1")).toBeTruthy();
    expect(button(/Make a version/).disabled).toBe(true);
    fireEvent.click(screen.getByLabelText(/I accept this change/));
    fireEvent.click(button(/Make a version/));
    expect(accept).toHaveBeenLastCalledWith(undefined);
    fireEvent.click(screen.getByLabelText(/Place 1/));
    fireEvent.click(button(/Make a version/));
    expect(accept).toHaveBeenLastCalledWith([1]);
    fireEvent.click(screen.getByLabelText(/Place 2/));
    expect(button(/Make a version/).disabled).toBe(true);
  });
  it("describes a place with its size before and after", () => {
    expect(place(offer.details[0], 0)).toBe(
      "Place 1 at 1.0, 2.0 mm · 0.40 → 0.80 mm",
    );
    expect(place(offer.details[1], 1)).toContain("0.40 → 0.90 mm");
  });
});
describe("Object edits", () => {
  const layer = {
    object: "column-001",
    region: "region-column-001",
    label: "stem",
    strategy: "satin",
    technique: "satin",
    alternatives: ["directional_fill"],
    reason: "narrow",
    status: "supported",
    review: "automatic",
    issues: [],
  } as Layer;
  it("sends only what changed, within the limits", () => {
    const save = vi.fn();
    render(<LayerRow o={layer} busy={false} save={save} />);
    expect(button(/with this edit/).disabled).toBe(true);
    fireEvent.change(screen.getByLabelText(/Row distance/), {
      target: { value: "0.9" },
    });
    expect(button(/with this edit/).disabled).toBe(true);
    fireEvent.change(screen.getByLabelText(/Row distance/), {
      target: { value: "0.5" },
    });
    fireEvent.change(screen.getByLabelText("Stitch type"), {
      target: { value: "directional_fill" },
    });
    fireEvent.click(button(/with this edit/));
    expect(save).toHaveBeenLastCalledWith([
      {
        op: "set_technique",
        object: "column-001",
        technique: "directional_fill",
      },
      { op: "set_spacing", object: "column-001", spacing_mm: 0.5 },
    ]);
    fireEvent.click(button(/Leave it out/));
    expect(save).toHaveBeenLastCalledWith([
      { op: "exclude", object: "column-001" },
    ]);
  });
  it("keeps edits only for the same reading", () => {
    const old = { ...defaults, width_mm: 60 };
    expect(sameReading(old, { ...old, fabric: "dark", artwork: null })).toBe(
      true,
    );
    expect(sameReading(old, { ...old, width_mm: 61 })).toBe(false);
    expect(sameReading(old, { ...old, crop: [0, 0, 9, 9] })).toBe(false);
    expect(sameReading(old, { ...old, cloth_rgb: null })).toBe(true);
    expect(sameReading(old, { ...old, cloth_rgb: [9, 9, 9] })).toBe(false);
  });
  it("lets a person name the cloth color and take it back", () => {
    const set = vi.fn();
    const view = render(<Tone label="Bare cloth" value={null} set={set} />);
    fireEvent.click(screen.getByLabelText("Bare cloth: name the color"));
    expect(set).toHaveBeenLastCalledWith([255, 255, 255]);
    view.rerender(<Tone label="Bare cloth" value={[195, 205, 5]} set={set} />);
    const field = screen.getByLabelText(
      "Bare cloth: color in the picture",
    ) as HTMLInputElement;
    expect(field.value).toBe("#c3cd05");
    fireEvent.change(field, { target: { value: "#0a10ff" } });
    expect(set).toHaveBeenLastCalledWith([10, 16, 255]);
    fireEvent.click(screen.getByLabelText("Bare cloth: name the color"));
    expect(set).toHaveBeenLastCalledWith(null);
  });
});
describe("Machines", () => {
  const rows = [
    {
      profile: "generic-dst-1",
      level: "strict",
      status: "EXPORTED",
      reason: null,
      note: "Digital checks only.",
    },
    {
      profile: "brother-pr1050x-j5",
      level: "experimental",
      status: "TEST_ONLY",
      reason: null,
      machine: "Brother PR1050X",
      note: "Not verified.",
    },
  ];
  const file = { name: "experimental-brother-pr1050x-j5.zip" } as FileRow;
  it("never calls an experimental profile exported", () => {
    render(<MachineRows rows={rows} busy={false} get={vi.fn()} />);
    expect(screen.getAllByText(/Test only/).length).toBe(1);
    expect(screen.queryByRole("button")).toBeNull();
  });
  it("opens a test file only after the operator confirms", () => {
    const get = vi.fn();
    render(
      <MachineRows
        rows={rows}
        test={{
          profile: "brother-pr1050x-j5",
          status: "EXPERIMENTAL",
          reason: null,
        }}
        file={file}
        busy={false}
        get={get}
      />,
    );
    expect(screen.getByText(/Not a qualified export/)).toBeTruthy();
    expect(button(/Download test package/).disabled).toBe(true);
    fireEvent.click(screen.getByRole("checkbox"));
    fireEvent.click(button(/Download test package/));
    expect(get).toHaveBeenCalledWith(file);
  });
  it("accepts only the known package names", () => {
    expect(allowed("experimental-melco-summit-j4.zip")).toBe(true);
    for (const n of [
      "other.zip",
      "experimental-../x.zip",
      "experimental-A.zip",
    ])
      expect(allowed(n)).toBe(false);
  });
  it("still refuses a strict file without its export", async () =>
    await expect(
      download(
        { name: "design.dst" } as FileRow,
        {
          state: "SUCCEEDED",
          quality: "SUPPORTED",
          machine: "REJECTED",
        } as Job,
        true,
      ),
    ).rejects.toThrow("unavailable"));
  it("lists fields in plain words", () =>
    expect(
      fits([
        { machine: "A", fits: true, turned_90_degrees: true },
        { machine: "B", fits: false, turned_90_degrees: false },
      ]),
    ).toBe("A: fits when turned by 90° · B: too large"));
});
describe("Reports", () => {
  it("shows both color measures", () => {
    const table = facts({
      quality: "SUPPORTED",
      machine: "REJECTED",
      stitches: 1200,
      regions: [],
      interpretation: {
        used: "objects",
        size_mm: [90, 107.9],
        audit: {
          wrong_color_share: 0.0045,
          wrong_color_share_with_edges: 0.0569,
        },
        moves: { cuts: 3 },
      },
    } as unknown as ObjectReport);
    expect(Object.fromEntries(table)).toMatchObject({
      "Other color": "0.45%",
      "Other color, edges included": "5.69%",
      Cuts: "3",
      "Details not sewn as drawn": "—",
    });
  });
  it("gives the four reasons for a stopped job different words", () => {
    const text = [
      "PROCESSING_TIMEOUT",
      "WORKER_INTERRUPTED",
      "JOB_CANCELLED",
      "RESOURCE_LIMIT_EXCEEDED",
      "INTERNAL_ERROR",
    ].map(explain);
    expect(new Set(text).size).toBe(5);
    for (const t of text) expect(t).not.toMatch(/_/);
  });
});
