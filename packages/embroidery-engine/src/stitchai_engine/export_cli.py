import argparse
from pathlib import Path
import json
from .stai import read_json, make_document, canonical
from .machine_export import Profile, write_export, output_directory
from .dst_reader import decode


def main(argv=None):
    p = argparse.ArgumentParser()
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--stai")
    group.add_argument("--layer", action="append")
    for key in ("commands", "validation", "settings", "constraints", "threads"):
        p.add_argument("--" + key)
    p.add_argument("--name", default="StitchAI")
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--validate-only", action="store_true")
    p.add_argument("--profile", choices=["generic-dst-v1"], default="generic-dst-v1")
    for k in (
        "width",
        "height",
        "margin",
        "origin_x",
        "origin_y",
        "maximum",
        "minimum",
        "jump_limit",
        "records",
        "tolerance",
        "trim",
    ):
        v = getattr(Profile(), k)
        p.add_argument(
            "--" + k.replace("_", "-"),
            default=v,
            type=type(v) if k in ("records", "jump_limit", "trim") else float,
        )
    args = p.parse_args(argv)
    try:
        with output_directory(args.output):
            return run(args)
    except (ValueError, OSError) as exc:
        print(str(exc))
        return 2


def run(args):
    try:
        if args.stai:
            if any(
                getattr(args, k)
                for k in (
                    "commands",
                    "validation",
                    "settings",
                    "constraints",
                    "threads",
                )
            ):
                raise ValueError(
                    "STAI input already contains source, settings and validation"
                )
            doc = read_json(args.stai)
        else:
            opt = lambda k: read_json(getattr(args, k)) if getattr(args, k) else None
            doc = make_document(
                args.name,
                [read_json(f) for f in args.layer],
                opt("settings"),
                opt("constraints"),
                opt("threads"),
            )
            if args.commands:
                stream = read_json(args.commands)
                if (
                    stream.get("status") != doc["status"]
                    or canonical(stream["commands"]) != canonical(doc["commands"])
                    or stream.get("origin_mm") != [0, 0]
                    or stream.get("initial_thread")
                    != next((c["color"] for c in doc["commands"]), None)
                ):
                    raise ValueError("provided global stream disagrees with source")
            if args.validation:
                report = read_json(args.validation)
                if report.get("status") != "supported" or any(
                    report.get(k) for k in ("errors", "excluded", "reviews", "warnings")
                ):
                    raise ValueError("source validation rejected")
        result = write_export(
            doc,
            args.output,
            Profile(**{k: getattr(args, k) for k in Profile.__dataclass_fields__}),
            args.validate_only,
        )
    except (ValueError, OSError, KeyError, TypeError) as exc:
        if (args.output / "export_validation.json").exists():
            from .machine_export import GENERATED

            for name in read_json(args.output / "export_validation.json").get(
                "files", []
            ):
                if name in GENERATED:
                    (args.output / name).unlink(missing_ok=True)
            (args.output / "design.dst").unlink(missing_ok=True)
            (args.output / "export_validation.json").write_bytes(
                canonical(dict(status="rejected", reason=str(exc)))
            )
        print(str(exc))
        return 2
    print(result.get("reason", result["status"]))
    return 2 if result["status"] == "rejected" else 0


def inspect(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("file", type=Path)
    p.add_argument("--max-records", type=int, default=200000)
    a = p.parse_args(argv)
    try:
        if not 0 < a.max_records <= 200000:
            raise ValueError("invalid record limit")
        with a.file.open("rb") as f:
            result = decode(f.read(513 + 3 * a.max_records), a.max_records)
        print(json.dumps(result))
        return 0
    except (ValueError, OSError) as exc:
        print(str(exc))
        return 2
