import { describe, it, expect, vi, afterEach } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { Areas, proposed, type Area } from "../src/areas";
import { Directions, Questions, type Question } from "../src/objects";
import { corner, proposed as local } from "../../local/areas.js";
import { defaults, sameReading } from "../src/domain";

afterEach(cleanup);
const button = (name: RegExp) =>
  screen.getByRole("button", { name }) as HTMLButtonElement;

function open(value: Area[] = []) {
  const set = vi.fn();
  render(<Areas picture="blob:x" value={value} set={set} />);
  const img = screen.getByAltText("Picture to mark areas in");
  Object.defineProperty(img, "naturalWidth", { value: 800 });
  Object.defineProperty(img, "naturalHeight", { value: 400 });
  fireEvent.load(img);
  const layer = screen.getByLabelText(/Click to set the corners/);
  layer.getBoundingClientRect = () =>
    ({ left: 10, top: 20, width: 200, height: 100 }) as DOMRect;
  const click = (x: number, y: number) =>
    fireEvent.click(layer, { clientX: x, clientY: y });
  return { set, click };
}

describe("areas that a person marks", () => {
  it("stores the corners in pixels of the picture", () => {
    const { set, click } = open();
    expect(button(/Add this area/).disabled).toBe(true);
    click(10, 20);
    click(110, 20);
    click(110, 70);
    fireEvent.click(button(/Add this area/));
    expect(set).toHaveBeenLastCalledWith([
      {
        kind: "artwork",
        points: [
          [0, 0],
          [400, 0],
          [400, 200],
        ],
      },
    ]);
  });
  it("marks cloth, takes back a corner and removes an area", () => {
    const old: Area = {
      kind: "artwork",
      points: [
        [1, 1],
        [9, 1],
        [9, 9],
      ],
    };
    const { set, click } = open([old]);
    fireEvent.change(screen.getByLabelText(/The next area is/), {
      target: { value: "cloth" },
    });
    for (const x of [10, 60, 110, 210]) click(x, 60);
    fireEvent.click(button(/last corner/));
    fireEvent.click(button(/Add this area/));
    const [first, second] = set.mock.lastCall![0];
    expect(first).toBe(old);
    expect(second.kind).toBe("cloth");
    expect(second.points).toHaveLength(3);
    fireEvent.click(button(/Remove area 1/));
    expect(set).toHaveBeenLastCalledWith([]);
  });
  it("uses the same positions in the local Studio", () => {
    const box = { left: 10, top: 20, width: 200, height: 100 };
    expect(corner(60, 45, box, [800, 400])).toEqual([200, 100]);
    expect(corner(999, -5, box, [800, 400])).toEqual([800, 0]);
  });
  it("reads the artwork again when an area changes", () => {
    const area: Area = {
      kind: "cloth",
      points: [
        [0, 0],
        [1, 0],
        [1, 1],
      ],
    };
    expect(sameReading(defaults, { ...defaults, areas: [] })).toBe(true);
    expect(sameReading(defaults, { ...defaults, areas: [area] })).toBe(false);
  });
});

describe("open questions", () => {
  const row: Question = {
    question:
      "90 mm² hardly differ from the cloth and are sewn as pale artwork.",
    advice: "Compare them with the picture.",
    objects: ["fill-001"],
    edit: { op: "confirm_ground" },
  };
  it("sends the answer of a person and nothing else", () => {
    const save = vi.fn();
    render(<Questions rows={[row]} busy={false} save={save} />);
    expect(save).not.toHaveBeenCalled();
    fireEvent.click(button(/This reading is right/));
    expect(save).toHaveBeenCalledExactlyOnceWith([{ op: "confirm_ground" }]);
  });
  it("offers no answer to a viewer", () => {
    render(<Questions rows={[row]} busy save={vi.fn()} />);
    expect(button(/This reading is right/).disabled).toBe(true);
  });
});

describe("thread direction", () => {
  const offer: Question = {
    question: "leaf: the picture shows lines at 30°, the rows run at 90°.",
    advice: "Turn the rows if these lines are thread.",
    objects: ["fill-002"],
    edit: { op: "set_angle", object: "fill-002", angle_deg: 30 },
  };
  const found = {
    looked_at_mm2: 200,
    clear_mm2: 20,
    close_share: 0.5,
    offers: [offer],
  };
  it("turns the rows only when a person asks for it", () => {
    const save = vi.fn();
    render(<Directions d={found} busy={false} save={save} />);
    expect(screen.getByText(/clear direction on 10.00%/)).toBeTruthy();
    expect(save).not.toHaveBeenCalled();
    fireEvent.click(button(/Turn the rows/));
    expect(save).toHaveBeenCalledExactlyOnceWith([offer.edit]);
  });
  it("says when the picture shows no direction", () => {
    const none = { looked_at_mm2: 200, clear_mm2: 0, offers: [] };
    render(<Directions d={none} busy={false} save={vi.fn()} />);
    expect(screen.getByText(/no clear thread direction/)).toBeTruthy();
  });
});

describe("areas that another program proposes", () => {
  const area = {
    kind: "cloth",
    points: [
      [0, 0],
      [9, 0],
      [9, 9],
    ],
  };
  const file = (v: object) => JSON.stringify({ size_px: [800, 400], ...v });
  it.each([
    ["web", proposed],
    ["local", local],
  ])("takes good ones and refuses the rest, %s", (_, read) => {
    expect(read(file({ areas: [{ ...area, note: 1 }] }), [800, 400])).toEqual([
      area,
    ]);
    for (const bad of [
      "no json",
      "null",
      file({ areas: [] }),
      file({ areas: Array(65).fill(area) }),
      file({ areas: [{ ...area, kind: "wall" }] }),
      file({ areas: [{ ...area, points: area.points.slice(1) }] }),
      file({ areas: [{ ...area, points: [[0, 0], [1], [2, 2]] }] }),
    ])
      expect(() => read(bad, [800, 400])).toThrow(/no proposed areas/);
    expect(() => read(file({ areas: [area] }), [400, 800])).toThrow(
      /another size/,
    );
  });
  it("replaces the list and says why a file is refused", async () => {
    const { set } = open();
    const pick = (text: string) =>
      fireEvent.change(screen.getByLabelText(/Load proposed areas/), {
        target: { files: [{ text: async () => text }] },
      });
    pick("no json");
    expect((await screen.findByRole("alert")).textContent).toMatch(/no prop/);
    expect(set).not.toHaveBeenCalled();
    pick(file({ areas: [area] }));
    await vi.waitFor(() => expect(set).toHaveBeenCalledWith([area]));
  });
});
