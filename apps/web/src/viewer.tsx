import { useState, useRef, useEffect, useLayoutEffect, useMemo } from "react";
import { create } from "zustand";
import {
  Play,
  Pause,
  StepForward,
  StepBack,
  ZoomIn,
  ZoomOut,
  Maximize,
  Grid2x2,
  Scan,
} from "lucide-react";
import { Playback, type Scene, type Options } from "../../simulator/playback";
import { type Design, pretty } from "./domain";
export const useView = create(() => ({
  mode: "Realistic",
  n: 0,
  playing: false,
  zoom: 1,
  x: 0,
  y: 0,
  speed: 1,
  grid: true,
  hoop: false,
  opts: {
    mode: "Thread",
    top: true,
    under: true,
    jumps: false,
    coverage: false,
  } as Options,
}));
export const change = useView.setState;
export const seek = (n: number) =>
  change({ mode: "Simulation", n, playing: false });
export function Player({ scene: s }: { scene: Scene }) {
  const { n, playing, speed } = useView(),
    total = s.events.length;
  const prefix = useMemo(() => {
    const a = [0];
    for (const e of s.events)
      a.push(a[a.length - 1] + Number(e.op === "STITCH"));
    return a;
  }, [s]);
  const toggle = () =>
    change({ mode: "Simulation", playing: !playing, n: n >= total ? 0 : n });
  useEffect(() => {
    if (!playing) return;
    let raf = 0,
      last = performance.now(),
      i = useView.getState().n,
      elapsed = s.events[i - 1]?.time || 0;
    function frame(now: number) {
      if (!document.hidden) {
        elapsed += ((now - last) * speed) / 1000;
        while (i < s.events.length && s.events[i].time <= elapsed) i++;
        change({ n: i, playing: i < s.events.length });
      }
      last = now;
      if (i < s.events.length) raf = requestAnimationFrame(frame);
    }
    raf = requestAnimationFrame(frame);
    return () => cancelAnimationFrame(raf);
  }, [s, playing, speed]);
  return (
    <div className="player">
      <div className="row">
        <button
          aria-label="Previous stitch event"
          disabled={!n}
          onClick={() => seek(n - 1)}
        >
          <StepBack />
        </button>
        <button
          className="primary"
          aria-label={playing ? "Pause" : "Play"}
          disabled={!total}
          onClick={toggle}
        >
          {playing ? <Pause /> : <Play />}
        </button>
        <button
          aria-label="Next stitch event"
          disabled={n >= total}
          onClick={() => seek(n + 1)}
        >
          <StepForward />
        </button>
        <select
          aria-label="Speed"
          value={speed}
          onChange={(e) => change({ speed: +e.target.value })}
        >
          {[0.5, 1, 2, 5, 10, 25].map((x) => (
            <option key={x} value={x}>
              {x}×
            </option>
          ))}
        </select>
      </div>
      <div className="track">
        <input
          aria-label="Timeline"
          type="range"
          min="0"
          max={total}
          value={n}
          onChange={(e) => seek(+e.target.value)}
        />
        <div>
          {s.blocks.map((b, i) => (
            <button
              key={i}
              title={"Thread block " + (i + 1)}
              aria-label={"Thread block " + (i + 1)}
              onClick={() => seek(b.start)}
              style={{
                background: b.rgb ? "rgb(" + b.rgb.join(",") + ")" : "gray",
                flex: Math.max(1, (s.blocks[i + 1]?.start ?? total) - b.start),
              }}
            />
          ))}
        </div>
      </div>
      <small>
        Event {n} / {total}
        <br />
        {prefix[n]} needle-down stitches
      </small>
    </div>
  );
}
function Canvas({ scene: s, d }: { scene: Scene; d: Design }) {
  const { opts, n, hoop } = useView(),
    canvas = useRef<HTMLCanvasElement>(null),
    player = useRef<Playback | null>(null);
  const [selected, select] = useState(-1);
  useLayoutEffect(() => {
    player.current = new Playback(canvas.current!, s, opts);
    player.current.seek(useView.getState().n);
    return () => {
      player.current?.dispose();
      player.current = null;
    };
  }, [s, opts]);
  useLayoutEffect(() => {
    player.current?.seek(n);
  }, [n]);
  const scale =
    0.81 *
    Math.min(
      1440 / Math.max(1, s.bounds[2] - s.bounds[0]),
      1080 / Math.max(1, s.bounds[3] - s.bounds[1]),
    );
  const e = s.events[selected >= 0 && selected < n ? selected : n - 1],
    last = s.events[n - 1];
  const x = 720 - ((s.bounds[0] + s.bounds[2]) * scale) / 2,
    y = 540 + ((s.bounds[1] + s.bounds[3]) * scale) / 2;
  return (
    <>
      <canvas
        width={1440}
        height={1080}
        ref={canvas}
        aria-label={"Stitch paths, " + n + " events executed"}
        onClick={(e) => {
          let r = e.currentTarget.getBoundingClientRect();
          select(
            player.current!.hit(
              ((e.clientX - r.left) * 1440) / r.width,
              ((e.clientY - r.top) * 1080) / r.height,
            ),
          );
        }}
      />
      <svg viewBox="0 0 1440 1080" aria-hidden="true">
        {hoop && (
          <rect
            x={x - (d.hoop_width * scale) / 2}
            y={y - (d.hoop_height * scale) / 2}
            width={d.hoop_width * scale}
            height={d.hoop_height * scale}
            stroke="#a87100"
            strokeWidth="3"
            fill="none"
            strokeDasharray="14 7"
          />
        )}
        {last && (
          <circle
            cx={x + last.end[0] * scale}
            cy={y - last.end[1] * scale}
            r="10"
            fill="#ef592e"
            stroke="white"
            strokeWidth="3"
          />
        )}
        <path
          d={"M100 1000h" + scale * 5}
          stroke="currentColor"
          strokeWidth="3"
        />
        <text x="100" y="980" fontSize="25">
          5 mm
        </text>
      </svg>
      {e && (
        <output>
          {pretty(e.op)} #{e.index + 1} ·{" "}
          {e.end.map((x) => x.toFixed(2)).join(", ")} mm · {e.length.toFixed(2)}{" "}
          mm · {e.role || "Role unknown"}
        </output>
      )}
    </>
  );
}
export function Viewport({
  scene,
  src,
  url,
  d,
  direction,
}: {
  scene?: Scene;
  src?: string;
  url?: string;
  d: Design;
  direction?: boolean;
}) {
  const { x, y, zoom, mode, grid, opts, hoop } = useView();
  const [split, set] = useState(50),
    [side, compare] = useState(false);
  const drag = useRef<number[] | undefined>(undefined);
  const sim = mode === "Simulation";
  const fit = () => change({ zoom: 1, x: 0, y: 0 });
  function magnify(k: number) {
    change({ zoom: Math.max(0.15, Math.min(8, zoom * k)) });
  }
  return (
    <div className="viewport">
      <div className="views">
        {[
          "Artwork",
          "Technical",
          "Realistic",
          "Transparent",
          ...(direction ? ["Direction"] : []),
          "Compare",
          "Simulation",
        ].map((v) => (
          <button
            key={v}
            disabled={!scene && v !== "Artwork"}
            aria-pressed={mode === v}
            onClick={() => change({ mode: v, playing: false })}
          >
            {v}
          </button>
        ))}
      </div>
      <div
        className={"stage " + (grid ? "gridlines" : "")}
        tabIndex={0}
        role="group"
        aria-label="Design viewport. Space plays. Arrow keys step."
        onKeyDown={(e) => {
          if (!scene || e.target !== e.currentTarget) return;
          if (e.key === " ") {
            e.preventDefault();
            change({
              mode: "Simulation",
              playing: !useView.getState().playing,
              n: nOrZero(),
            });
          } else if (e.key === "ArrowRight" || e.key === "ArrowLeft")
            seek(
              Math.max(
                0,
                Math.min(
                  scene.events.length,
                  useView.getState().n + (e.key === "ArrowRight" ? 1 : -1),
                ),
              ),
            );
          function nOrZero() {
            let n = useView.getState().n;
            return n === scene?.events.length ? 0 : n;
          }
        }}
        onPointerDown={(e) => {
          if ((e.target as Element).closest("input,select,button")) return;
          drag.current = [e.clientX - x, e.clientY - y];
          (e.target as Element).setPointerCapture(e.pointerId);
        }}
        onPointerMove={(e) => {
          if (drag.current && e.buttons)
            change({
              x: e.clientX - drag.current[0],
              y: e.clientY - drag.current[1],
            });
        }}
        onPointerUp={() => (drag.current = undefined)}
        onPointerCancel={() => (drag.current = undefined)}
      >
        <div
          className="paper"
          style={{
            transform: "translate(" + x + "px," + y + "px) scale(" + zoom + ")",
          }}
        >
          {sim && scene ? (
            <Canvas scene={scene} d={d} />
          ) : mode === "Compare" ? (
            <div className={side ? "pair" : "split"}>
              <img src={src} alt="Source" />
              <img
                src={url}
                alt="Realistic embroidery"
                style={{ clipPath: side ? "" : "inset(0 0 0 " + split + "%)" }}
              />
              {!side && <i style={{ left: split + "%" }} />}
            </div>
          ) : (mode === "Artwork" ? src : url) ? (
            <img
              alt={mode + " preview"}
              draggable={false}
              src={mode === "Artwork" ? src : url}
            />
          ) : (
            <span>
              {(mode === "Artwork" ? src : url) === ""
                ? "Preview unavailable"
                : "Loading preview…"}
            </span>
          )}
        </div>
        {mode === "Compare" && (
          <div className="floating">
            <button onClick={() => compare(!side)}>
              {side ? "Split comparison" : "Side by side"}
            </button>
            {!side && (
              <input
                aria-label="Split position"
                type="range"
                value={split}
                onChange={(e) => set(+e.target.value)}
              />
            )}
            <small>Artwork / Thread · fit separately</small>
          </div>
        )}
        {sim && (
          <div className="floating">
            <select
              aria-label="Rendering mode"
              value={opts.mode}
              onChange={(e) =>
                change({ opts: { ...opts, mode: e.target.value } })
              }
            >
              <option>Thread</option>
              <option>Technical</option>
              {scene?.events.some((e) => e.quantized) && (
                <option>Grid comparison</option>
              )}
            </select>
            {(["top", "under", "jumps", "coverage"] as const).map((k) => (
              <label key={k}>
                <input
                  type="checkbox"
                  checked={opts[k]}
                  onChange={() => change({ opts: { ...opts, [k]: !opts[k] } })}
                />
                {
                  {
                    top: "Top",
                    under: "Underlay",
                    jumps: "Jumps",
                    coverage: "Gaps",
                  }[k]
                }
              </label>
            ))}
          </div>
        )}
        <div className="tools">
          <button
            title="Toggle grid"
            aria-pressed={grid}
            onClick={() => change({ grid: !grid })}
          >
            <Grid2x2 />
          </button>
          {sim && (
            <button
              title="Hoop overlay"
              aria-pressed={hoop}
              onClick={() => {
                change({ hoop: !hoop });
                if (!hoop && scene) {
                  const b = scene.bounds;
                  change({
                    x: 0,
                    y: 0,
                    zoom: Math.min(
                      1,
                      Math.max((b[2] - b[0]) / 1440, (b[3] - b[1]) / 1080) /
                        Math.max(d.hoop_width / 1440, d.hoop_height / 1080),
                    ),
                  });
                }
              }}
            >
              <Scan />
            </button>
          )}
          <button title="Zoom out" onClick={() => magnify(0.8)}>
            <ZoomOut />
          </button>
          <button onClick={fit}>{Math.round(zoom * 100)}%</button>
          <button title="Zoom in" onClick={() => magnify(1.25)}>
            <ZoomIn />
          </button>
          <button title="Fit design" onClick={fit}>
            <Maximize />
          </button>
        </div>
      </div>
      {scene && <Player scene={scene} />}
    </div>
  );
}
