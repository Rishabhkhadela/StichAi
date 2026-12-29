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
import {
  MarkKinds,
  Places,
  SizeTable,
  Ways,
  type Disputed,
} from "../src/decisions";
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
describe("Disputed places", () => {
  const spot = (id: string, more: Partial<Disputed> = {}): Disputed => ({
    id,
    kind: "faint",
    at_mm: [1, 1],
    area_mm2: 4.2,
    outline: [
      [0, 0],
      [2, 0],
      [2, 2],
    ],
    rgb: [240, 230, 220],
    cloth_rgb: [255, 255, 255],
    contrast: 30,
    read_as: "artwork",
    why: "This part differs from the cloth by only 30 of 255.",
    decision: null,
    objects: ["fill-001"],
    ...more,
  });
  const canvas = {
    size_px: [100, 50] as [number, number],
    center_px: [50, 25] as [number, number],
    mm_per_pixel: 0.1,
  };
  it("chooses nothing by itself and sends only what a person answered", () => {
    const save = vi.fn();
    render(
      <Places
        rows={[
          spot("place-01"),
          spot("place-02"),
          spot("small-places", { outline: [], at_mm: null, places: 7 }),
        ]}
        canvas={canvas}
        busy={false}
        save={save}
      />,
    );
    const radios = screen.getAllByRole("radio") as HTMLInputElement[];
    expect(radios.length).toBe(6);
    expect(radios.some((r) => r.checked)).toBe(false);
    expect(button(/Make a version/).disabled).toBe(true);
    expect(screen.getByText(/7 smaller places/)).toBeTruthy();
    fireEvent.click(radios[3]);
    fireEvent.click(button(/Make a version with 1 decision/));
    expect(save).toHaveBeenLastCalledWith({ "place-02": "cloth" });
    // Y points up in the design and down in the picture.
    const first = document.querySelector("polygon")!;
    expect(first.getAttribute("points")).toBe("50,25 70,25 70,5");
  });
  it("answers places that look alike together, only on a click", () => {
    const save = vi.fn();
    render(
      <Places
        rows={[
          spot("place-01"),
          spot("place-02", { rgb: [232, 226, 221] }),
          spot("place-03", { rgb: [180, 190, 230] }),
        ]}
        canvas={canvas}
        picture="blob:x"
        busy={false}
        save={save}
      />,
    );
    expect(button(/Make a version/).disabled).toBe(true);
    expect(screen.getByText("0 of 3 answered")).toBeTruthy();
    fireEvent.click(button(/All of them are artwork/));
    expect(screen.getByText("2 of 3 answered")).toBeTruthy();
    // One of them can still be answered differently.
    const radios = screen.getAllByRole("radio") as HTMLInputElement[];
    expect(radios.map((r) => r.checked)).toEqual(
      [1, 0, 1, 0, 0, 0].map(Boolean),
    );
    fireEvent.click(radios[3]);
    fireEvent.click(button(/Make a version with 2 decisions/));
    expect(save).toHaveBeenLastCalledWith({
      "place-01": "artwork",
      "place-02": "cloth",
    });
    // The chosen place is enlarged beside the map.
    const near = screen.getByLabelText("Place 1 enlarged");
    expect(near.getAttribute("viewBox")).toBe("39.5 -5.5 51 51");
  });
  it("says so when there is nothing to decide", () => {
    render(<Places rows={[]} canvas={canvas} busy={false} save={vi.fn()} />);
    expect(screen.getByText(/agree everywhere/)).toBeTruthy();
  });
});
describe("Ways and sizes", () => {
  it("names the version and what still needs an approval", () => {
    const make = vi.fn();
    const props = { small: 1, savings: 2, busy: false, make };
    const view = render(<Ways changed={false} approved={false} {...props} />);
    expect(screen.getByText(/This is the version you see/)).toBeTruthy();
    // Professional is the advice, because it never takes a color away.
    expect(screen.getByText(/Recommended for most artwork/)).toBeTruthy();
    expect(screen.getAllByText(/Recommended/)).toHaveLength(1);
    expect(screen.getByText(/stays a decision of its own/)).toBeTruthy();
    fireEvent.click(button(/Prepare Production Optimized/));
    expect(make).toHaveBeenLastCalledWith("production");
    view.rerender(<Ways changed approved={false} {...props} small={0} />);
    expect(screen.getByText(/complete only after an approval/)).toBeTruthy();
    expect(button(/Prepare Professional Embroidery/).disabled).toBe(true);
  });
  it("marks sizes beyond the chosen hoop and calls estimates estimates", () => {
    const row = {
      width_mm: 100,
      height_mm: 80,
      estimated: false,
      details_share: 0.955,
      details_not_sewn: 3,
      openings: 10,
      openings_open: 8,
      fits_selected_hoop: true,
      machines: ["Brother PR1050X"],
      stitches: 12000,
      color_changes: 4,
      cuts: 90,
      coarse_picture: false,
    };
    const large = {
      width_mm: 200,
      estimated: true,
      fits_selected_hoop: false,
      class: "simplify",
      reasons: ["about 2182 separate shapes"],
    };
    render(
      <SizeTable
        d={{
          sizes: [row, { ...row, ...large }],
          minimum_width_mm: 90,
          advised_width_mm: 100,
          why: "98.9% of the details and openings can be shown",
          notes: ["The other sizes are estimates"],
        }}
      />,
    );
    expect(screen.getByText(/From 90 mm wide/)).toBeTruthy();
    expect(screen.getByText("100 mm (this version)")).toBeTruthy();
    expect(screen.getByText("Larger than your hoop")).toBeTruthy();
    expect(screen.getByText(/are estimates/)).toBeTruthy();
    expect(screen.getByText("Converted and measured")).toBeTruthy();
    expect(screen.getByText(/Too many shapes/)).toBeTruthy();
    expect(screen.getByText("About 2182 separate shapes.")).toBeTruthy();
  });
  it("lists only the kinds of marks that occur", () => {
    const none = { marks: 0, feasible: 0 };
    render(
      <MarkKinds
        marks={{ decoration: { marks: 5, feasible: 4 }, noise: none }}
      />,
    );
    expect(screen.getByText(/Meaningful decoration · 5/)).toBeTruthy();
    expect(screen.queryByText(/Noise/)).toBeNull();
  });
});
describe("Machines", () => {
  it("offers the search for more stops only where it can help", () => {
    const search = vi.fn();
    const one = {
      level: "experimental",
      status: "NOT_POSSIBLE",
      reason: "1 movement is longer than 36.3 mm.",
      note: "",
    };
    render(
      <MachineRows
        rows={[
          { ...one, profile: "brother-pr1050x-j5", more_visits: true },
          { ...one, profile: "melco-j4", more_visits: false },
        ]}
        busy={false}
        get={vi.fn()}
        search={search}
      />,
    );
    fireEvent.click(button(/more thread stops/));
    expect(search).toHaveBeenLastCalledWith("brother-pr1050x-j5");
  });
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
