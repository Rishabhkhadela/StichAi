import argparse
import hashlib
import json
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from .simulation import load_scene, retime
from .simulation_render import render
from .stai import canonical, make_document, read_json, stored


def page(data):
    """The simulation page as bytes, for a scene that is written as canonical JSON.

    The scene of a large design takes some 50 MB. It is copied as rarely as possible.
    """
    assets = files("stitchai_engine")
    source = assets.joinpath("simulator.html").read_text()
    script = assets.joinpath("simulator.js").read_text()
    head, tail = (
        part.replace("/*SIMULATOR_JS*/", script).encode()
        for part in source.split(">null</script>")
    )
    scene = data.replace(b"<", b"\\u003c")
    return b"".join([head, b">", scene, b"</script>", tail])


def viewer(scene):
    return page(canonical(scene)).decode()


def generate(
    scene,
    out,
    size=1024,
    width=0.32,
    fabric="linen",
    light=45,
    count=None,
    block=None,
    role=None,
    scene_only=False,
    mode="all",
    material=None,
):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    marker = out / "artifact_manifest.json"
    old = read_json(marker) if marker.exists() else {}
    if old and old.get("producer") != "stitchai-simulate":
        raise ValueError("unrelated output manifest")
    with TemporaryDirectory(dir=out) as temp:
        folder = Path(temp)

        def dump(name, data):
            (folder / name).write_bytes(canonical(data))

        dump("simulation_scene.json", scene)
        dump("simulation_statistics.json", scene["stats"])
        dump("thread_blocks.json", scene["blocks"])
        dump(
            "simulation_validation.json",
            dict(
                source=scene["source_status"],
                export=scene["export_status"],
                warnings=scene["warnings"],
            ),
        )
        dump(
            "playback_timeline.json",
            [[e["index"], e["op"], e["time"], e["end"]] for e in scene["events"]],
        )
        (folder / "simulator.html").write_text(viewer(scene))
        times = {}

        def view(name, kind, **options):
            start = perf_counter()
            opts = dict(
                size=size,
                width=width,
                fabric=fabric,
                light=light,
                count=count,
                block=block,
                role=role,
            )
            opts.update(material or {})
            opts.update(options)
            result = render(scene, kind, svg=name.endswith(".svg"), **opts)
            if isinstance(result, bytes):
                (folder / name).write_bytes(result)
            else:
                result.save(folder / name)
            times[name] = perf_counter() - start

        if not scene_only:
            counts = scene["stats"]["counts"]
            events = scene["events"]
            if mode in ("all", "technical"):
                view("technical_preview.svg", "technical")
                view("technical_preview.png", "technical")
            if mode in ("all", "realistic"):
                view("realistic_preview.png", "realistic")
            if mode == "all":
                view("command_events.svg", "events")
                view("transparent_preview.png", "realistic", fabric="transparent")
                view("fabric_preview.png", "fabric")
                for tag, filename in (
                    ("UNDERLAY", "underlay_preview.png"),
                    ("TOP_STITCH", "top_stitch_preview.png"),
                ):
                    if any(e.get("role") == tag for e in events):
                        view(filename, "technical", role=tag)
                if counts.get("STITCH"):
                    view("needle_positions.svg", "needles")
                    view("penetration_density.png", "density")
                    view("stitch_length_heatmap.png", "length")
                if counts.get("JUMP"):
                    view("jump_paths.svg", "jumps")
                if counts.get("TRIM"):
                    view("trim_locations.svg", "trims")
                if scene["hoop"]:
                    view("hoop_preview.svg", "hoop")
                if scene["regions"]:
                    view("coverage_overlay.png", "coverage")
                if any("error" in e for e in events):
                    view("quantization_error_heatmap.png", "error")
                    view(
                        (
                            "original_vs_decoded.png"
                            if scene["kind"] == "decoded DST"
                            else "original_vs_quantized.svg"
                        ),
                        "comparison",
                    )
                if any(e.get("invalid") for e in events):
                    view("invalid_movements.svg", "invalid")
                for pct in (0, 25, 50, 75, 100):
                    view(
                        f"playback_{pct:03}.png",
                        "realistic",
                        count=len(events) * pct // 100,
                    )
        dump("render_benchmark.json", times)
        hashes = {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()
        }
        for name in hashes:
            if (out / name).exists() and name not in old.get("files", {}):
                raise ValueError("unrelated destination file: " + name)
        for name, digest in old.get("files", {}).items():
            p = out / name
            if (
                Path(name).name == name
                and name not in hashes
                and p.is_file()
                and hashlib.sha256(p.read_bytes()).hexdigest() == digest
            ):
                p.unlink()
        for p in list(folder.iterdir()):
            p.replace(out / p.name)
        dump("artifact_manifest.json", dict(producer="stitchai-simulate", files=hashes))
        (folder / "artifact_manifest.json").replace(marker)


def main(argv=None):
    p = argparse.ArgumentParser()
    for arg in ("stai", "dst", "chart", "manifest", "validation"):
        p.add_argument("--" + arg, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--mode", choices=["all", "technical", "realistic"], default="all")
    p.add_argument("--size", type=int, default=1024)
    p.add_argument("--width", type=float, default=0.32)
    p.add_argument(
        "--fabric",
        choices=["linen", "plain", "dark", "denim", "transparent"],
        default="linen",
    )
    p.add_argument("--light", type=float, default=45)
    g = p.add_mutually_exclusive_group()
    g.add_argument("--count", type=int)
    g.add_argument("--percent", type=float, default=100)
    p.add_argument("--block", type=int)
    p.add_argument("--role", choices=["UNDERLAY", "TOP_STITCH"])
    p.add_argument("--limit", type=int, default=200000)
    p.add_argument("--scene-only", action="store_true")
    for name, default in dict(
        highlight=0.3,
        shadow=0.4,
        roughness=0.5,
        ambient=0.9,
        texture_scale=1.0,
        texture_angle=0.0,
        texture_intensity=0.12,
    ).items():
        p.add_argument("--" + name.replace("_", "-"), type=float, default=default)
    p.add_argument("--fabric-color")
    p.add_argument("--layer", action="append", type=Path)
    for arg in ("commands", "settings", "constraints"):
        p.add_argument("--" + arg, type=Path)
    for arg, v in dict(
        spm=600, jump_speed=50, trim_seconds=0.4, color_seconds=2, stop_seconds=1
    ).items():
        p.add_argument("--" + arg.replace("_", "-"), type=float, default=v)
    a = p.parse_args(argv)
    try:
        if (
            not 0 < a.limit <= 200000
            or not 128 <= a.size <= 2048
            or not 0 <= a.percent <= 100
        ):
            raise ValueError("resource or playback range")
        with TemporaryDirectory() as temp:
            if a.layer:
                if a.stai or a.dst or not a.commands:
                    raise ValueError("Phase 8 input requires layers and command stream")
                stream = read_json(a.commands)
                doc = make_document(
                    "Phase 8 command stream",
                    [read_json(p) for p in a.layer],
                    read_json(a.settings) if a.settings else None,
                    read_json(a.constraints) if a.constraints else None,
                )
                if (
                    stream.get("status") != doc["status"]
                    or canonical(doc["commands"]) != canonical(stream["commands"])
                    or stream.get("origin_mm") != [0, 0]
                    or stream.get("initial_thread")
                    != next((c["color"] for c in doc["commands"]), None)
                ):
                    raise ValueError("stream disagrees with regenerated source")
                a.stai = Path(temp) / "input.stai"
                a.stai.write_bytes(stored(doc))
            elif a.commands or a.constraints or a.settings:
                raise ValueError("Phase 8 inputs require source layers")
            scene = load_scene(
                stai=a.stai,
                dst=a.dst,
                chart=a.chart,
                manifest=a.manifest,
                validation=a.validation,
                limit=a.limit,
            )
        retime(
            scene, a.spm, a.jump_speed, a.trim_seconds, a.color_seconds, a.stop_seconds
        )
        count = (
            a.count
            if a.count is not None
            else int(len(scene["events"]) * a.percent / 100)
        )
        if (
            not 0 <= count <= len(scene["events"])
            or a.block is not None
            and not 0 <= a.block < len(scene["blocks"])
        ):
            raise ValueError("timeline or block outside scene")
        generate(
            scene,
            a.output,
            a.size,
            a.width,
            a.fabric,
            a.light,
            count,
            a.block,
            a.role,
            a.scene_only,
            a.mode,
            {
                k: getattr(a, k)
                for k in (
                    "highlight",
                    "shadow",
                    "roughness",
                    "ambient",
                    "texture_scale",
                    "texture_angle",
                    "texture_intensity",
                    "fabric_color",
                )
            },
        )
    except (ValueError, KeyError, OSError, TypeError, IndexError) as exc:
        print(str(exc))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
