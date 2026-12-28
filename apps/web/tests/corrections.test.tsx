import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { Corrections } from "../src/corrections";
import { LookList, SideBySide, type Look } from "../src/look";
import {
  drawn,
  end,
  pick,
  simpler,
  toMm,
  toPixel,
  type Graph,
  type Point,
  type Shape,
} from "../src/geometry";

afterEach(cleanup);
const button = (name: RegExp) =>
  screen.getByRole("button", { name }) as HTMLButtonElement;
// 10 pixels for a millimeter, the design's middle in the middle of the picture.
const canvas = {
  size_px: [400, 400] as Point,
  center_px: [200, 200] as Point,
  mm_per_pixel: 0.1,
};
const square = (x: number, y: number, r: number): Point[] => [
  [x - r, y - r],
  [x + r, y - r],
  [x + r, y + r],
  [x - r, y + r],
  [x - r, y - r],
];
const thing = (id: string, more: Partial<Shape>): Shape => ({
  id,
  label: id,
  kind: "region",
  color: "ink-1",
  geometry: null,
  strokes: [],
  intent: { technique: "tatami", alternatives: ["satin"] },
  review: "automatic",
  ...more,
});
const line = (id: string, points: Point[], color = "ink-2") =>
  thing(id, {
    kind: "line_drawing",
    color,
    strokes: [{ a: 0, b: 1, points, widths: [0.5, 0.5] }],
  });
const graph: Graph = {
  width_mm: 40,
  height_mm: 40,
  colors: { "ink-1": [200, 0, 0], "ink-2": [0, 0, 0] },
  objects: [
    thing("big", {
      geometry: { type: "Polygon", coordinates: [square(-8, 0, 8)] },
    }),
    thing("small", {
      geometry: { type: "Polygon", coordinates: [square(-8, 0, 2)] },
    }),
    line("left", [
      [2, 10],
      [6, 10],
    ]),
    line("right", [
      [9, 10],
      [14, 10],
    ]),
    line(
      "other",
      [
        [9, 14],
        [14, 14],
      ],
      "ink-1",
    ),
  ],
};
function open() {
  const save = vi.fn();
  render(
    <Corrections
      graph={graph}
      canvas={canvas}
      picture="blob:x"
      stitches="blob:y"
      busy={false}
      save={save}
    />,
  );
  const sheet = screen.getByLabelText("Click to correct the artwork");
  sheet.getBoundingClientRect = () =>
    ({ left: 0, top: 0, width: 800, height: 800 }) as DOMRect;
  const click = (x: number, y: number) => {
    const [px, py] = toPixel(canvas, [x, y]);
    fireEvent.click(sheet, { clientX: px * 2, clientY: py * 2 });
  };
  const tool = (value: string) =>
    fireEvent.change(screen.getByLabelText("Tool"), { target: { value } });
  const sent = () => {
    fireEvent.click(button(/Sew a new version/));
    return save.mock.calls[save.mock.calls.length - 1][0];
  };
  return { save, sheet, click, tool, sent };
}

describe("shapes over the picture", () => {
  it("turns millimeters into pixels and back", () => {
    expect(toPixel(canvas, [1, 2])).toEqual([210, 180]);
    expect(toMm(canvas, [210, 180])).toEqual([1, 2]);
    expect(drawn(canvas, graph.objects[2])).toBe(
      "M220.00 100.00L260.00 100.00",
    );
  });
  it("means the smaller object and the nearest line end", () => {
    expect(pick(graph.objects, [-8, 0])?.id).toBe("small");
    expect(pick(graph.objects, [-14, 5])?.id).toBe("big");
    expect(pick(graph.objects, [4, 10.3])?.id).toBe("left");
    expect(pick(graph.objects, [18, -18])).toBeUndefined();
    expect(end(graph.objects, [7, 10])?.at).toEqual([6, 10]);
    expect(end(graph.objects, [-8, 0])).toBeUndefined();
  });
  it("keeps the corners and drops points on a straight side", () => {
    const ring: Point[] = [
      [0, 0],
      [5, 0.01],
      [10, 0],
      [10, 10],
      [5, 10],
      [0, 10],
      [0, 0],
    ];
    expect(simpler(ring)).toEqual([
      [0, 0],
      [10, 0],
      [10, 10],
      [0, 10],
    ]);
  });
});

describe("Correcting the artwork", () => {
  it("draws a missing line in the chosen thread", () => {
    const { click, tool, sent } = open();
    expect(button(/Sew a new version/).disabled).toBe(true);
    tool("add_line");
    fireEvent.change(screen.getByLabelText("Thread"), {
      target: { value: "ink-2" },
    });
    click(0, -10);
    expect(button(/Finish/).disabled).toBe(true);
    click(5, -10);
    click(9, -9);
    fireEvent.click(button(/last point/));
    fireEvent.click(button(/Finish/));
    expect(sent()).toEqual([
      {
        op: "add_line",
        points: [
          [0, -10],
          [5, -10],
        ],
        width_mm: 0.6,
        color: "ink-2",
      },
    ]);
  });
  it("extends a line from its real end and refuses a place without one", () => {
    const { click, tool, sent } = open();
    tool("extend_line");
    click(-15, -15);
    expect(screen.getByRole("alert").textContent).toMatch(/No end/);
    click(14.5, 9.8);
    click(17, 8);
    fireEvent.click(button(/Finish/));
    expect(sent()).toEqual([
      {
        op: "extend_line",
        object: "right",
        points: [
          [14, 10],
          [17, 8],
        ],
      },
    ]);
  });
  it("joins two ends of the same thread only", () => {
    const { click, tool, sent } = open();
    tool("join_lines");
    click(6.2, 10);
    click(9, 14);
    expect(screen.getByRole("alert").textContent).toMatch(/different threads/);
    click(8.8, 10);
    fireEvent.click(button(/Finish/));
    expect(sent()).toEqual([
      {
        op: "join_lines",
        object: "left",
        other: "right",
        points: [
          [6, 10],
          [9, 10],
        ],
      },
    ]);
  });
  it("marks cloth and artwork as real objects of the plan", () => {
    const { click, tool, sent } = open();
    const around: Point[] = [
      [-9, -1],
      [-7, -1],
      [-7, 1],
    ];
    tool("protect_opening");
    around.forEach((p) => click(...p));
    fireEvent.click(button(/Finish/));
    tool("add_area");
    around.forEach(([x, y]) => click(x + 15, y - 10));
    fireEvent.click(button(/Finish/));
    const [first, second] = sent();
    expect(first).toEqual({ op: "protect_opening", outline: around });
    expect(second.op).toBe("add_area");
    expect(second.color).toBe("ink-1");
    expect(second.outline).toHaveLength(3);
  });
  it("moves a corner with the keys and keeps the openings", () => {
    const { click, tool, sent } = open();
    click(-8, 0);
    tool("set_outline");
    expect(button(/Use this outline/).disabled).toBe(true);
    const corner = screen.getByLabelText("Corner 1");
    fireEvent.focus(corner);
    fireEvent.keyDown(corner, { key: "ArrowLeft" });
    fireEvent.keyDown(corner, { key: "ArrowDown", shiftKey: true });
    fireEvent.click(button(/Use this outline/));
    expect(sent()).toEqual([
      {
        op: "set_outline",
        object: "small",
        outline: [
          [-10.1, -3],
          [-6, -2],
          [-6, 2],
          [-10, 2],
        ],
        holes: [],
      },
    ]);
  });
  it("brings a color back as a thread and gives it to an object", () => {
    const { click, sent } = open();
    fireEvent.change(screen.getByLabelText("Color of the new thread"), {
      target: { value: "#0050a0" },
    });
    fireEvent.click(button(/Add this thread/));
    click(-8, 0);
    fireEvent.change(screen.getByLabelText("Thread of this object"), {
      target: { value: "ink-3" },
    });
    fireEvent.change(screen.getByLabelText("Stitch type of this object"), {
      target: { value: "satin" },
    });
    fireEvent.click(button(/Note this change/));
    expect(sent()).toEqual([
      { op: "add_thread", color: "ink-3", rgb: [0, 80, 160] },
      { op: "set_color", object: "small", color: "ink-3" },
      { op: "set_technique", object: "small", technique: "satin" },
    ]);
  });
  it("undoes and redoes, and a new correction ends the redo", () => {
    const { click, tool, sent } = open();
    tool("choose");
    click(-8, 0);
    fireEvent.click(button(/Leave it out/));
    click(-14, 5);
    fireEvent.click(button(/Leave it out/));
    fireEvent.click(button(/^Undo$/));
    fireEvent.click(button(/^Undo$/));
    expect(button(/Sew a new version/).disabled).toBe(true);
    expect(button(/^Undo$/).disabled).toBe(true);
    fireEvent.click(button(/^Redo$/));
    expect(sent()).toEqual([{ op: "exclude", object: "small" }]);
    click(4, 10);
    fireEvent.click(button(/Leave it out/));
    expect(button(/^Redo$/).disabled).toBe(true);
    expect(sent()).toEqual([
      { op: "exclude", object: "small" },
      { op: "exclude", object: "left" },
    ]);
  });
  it("zooms, and a click still means the same place", () => {
    const { sheet, sent, click } = open();
    fireEvent.click(button(/Larger/));
    fireEvent.click(button(/Larger/));
    expect(sheet.style.width).toBe("400%");
    click(-8, 0);
    fireEvent.click(button(/Leave it out/));
    expect(sent()[0].object).toBe("small");
  });
});

describe("Does it look right", () => {
  const look: Look = {
    version: "perceptual-1",
    measured: true,
    doubtful: true,
    likeness: 0.8,
    finer_than_thread_share: 0.31,
    advice: ["shades", "larger", "places"],
    box_px: [100, 100, 300, 300],
    findings: [
      {
        kind: "colors_merged",
        major: true,
        share: 0.2,
        area_mm2: 40,
        rgb: [0, 90, 0],
        with_rgb: [10, 10, 10],
        sewn_as_rgb: [20, 60, 20],
        places: [{ box_mm: [-5, -4, 5, 4], area_mm2: 40 }],
      },
      {
        kind: "not_sewn",
        major: false,
        share: 0.012,
        area_mm2: 3,
        places: [{ box_mm: [0, 0, 1, 1], area_mm2: 1 }],
      },
    ],
  };
  it("says what differs and offers only choices of a person", () => {
    const again = vi.fn();
    const view = render(
      <LookList d={look} busy={false} larger open={vi.fn()} again={again} />,
    );
    expect(screen.getByText(/look different from your picture/)).toBeTruthy();
    expect(screen.getByText(/Two colors share one thread · 20%/)).toBeTruthy();
    expect(
      screen.getByText(/Pale parts are not sewn · 1.2% · small/),
    ).toBeTruthy();
    expect(again).not.toHaveBeenCalled();
    fireEvent.click(button(/shades kept apart/));
    expect(again).toHaveBeenLastCalledWith("shades");
    fireEvent.click(button(/larger version/));
    expect(again).toHaveBeenLastCalledWith("enlarged");
    view.rerender(
      <LookList
        d={{ ...look, doubtful: false, findings: [], advice: [] }}
        busy={false}
        larger={false}
        open={vi.fn()}
        again={again}
      />,
    );
    expect(screen.getByText(/No large visible difference/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /again/ })).toBeNull();
  });
  it("shows picture, objects and stitches in the same frame with the places", () => {
    render(
      <SideBySide
        canvas={canvas}
        picture="blob:x"
        stitches="blob:y"
        graph={graph}
        look={look}
      />,
    );
    const three = ["Picture", "Objects", "Stitches"].map((n) =>
      screen.getByRole("img", { name: n }),
    );
    for (const s of three) {
      expect(s.getAttribute("viewBox")).toBe("100 100 200 200");
      expect(s.querySelectorAll("rect")).toHaveLength(2);
    }
    const r = three[0].querySelector("rect.major")!;
    expect(
      ["x", "y", "width", "height"].map((k) => +r.getAttribute(k)!),
    ).toEqual([150, 160, 100, 80]);
    expect(three[1].querySelectorAll("path")).toHaveLength(5);
    fireEvent.click(screen.getByLabelText(/places that differ/));
    expect(three[2].querySelectorAll("rect")).toHaveLength(0);
  });
});
