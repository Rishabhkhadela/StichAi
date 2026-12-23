"""Separate engineering-only CLI. Never publishes to Studio or replaces a job."""

import argparse
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from .controller import PROFILES, WARNING, prepare
from .machine_export import Profile
from .stai import canonical, read_json, verification_scope


def save(destination, source, profile, limits, candidate):
    doc, changes, (data, decoded, steps, chart, report) = candidate
    manifest = dict(
        report,
        source=source["sha256"],
        native=doc["sha256"],
        changes=changes,
        geometry_limits=asdict(limits),
        qualified=False,
    )
    destination.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory(dir=destination) as stage:
        root = Path(stage)
        for name, item in (
            ("experimental.stai", doc),
            ("decoded.json", decoded),
            ("thread_chart.json", chart),
            ("record_map.json", steps),
            ("experimental.json", manifest),
        ):
            (root / name).write_bytes(canonical(item))
        (root / "READ-FIRST.txt").write_text(
            profile + "\n" + report["settings"] + "\n" + WARNING + "\n", encoding="utf8"
        )
        filename = "EXPERIMENTAL-" + profile + ".dst"
        (root / filename).write_bytes(data)
        for f in sorted(root.iterdir(), key=lambda p: p.suffix == ".dst"):
            f.replace(destination / f.name)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stai", required=True, type=Path)
    p.add_argument("--profile", required=True, choices=sorted(PROFILES))
    p.add_argument("--output", required=True, type=Path)
    p.add_argument(
        "--allow-replan",
        action="store_true",
        help="Permit new top-fill paths and stitch directions. Review the separate STAI.",
    )
    for key in ("width", "height", "margin"):
        p.add_argument("--" + key, type=float, required=True)
    args = p.parse_args(argv)
    print(WARNING)
    try:
        limits = Profile(width=args.width, height=args.height, margin=args.margin)
        doc = read_json(args.stai)
        with verification_scope():
            candidate = prepare(
                doc, args.profile, limits, allow_replan=args.allow_replan
            )
            save(args.output, doc, args.profile, limits, candidate)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        p.error(str(exc))
    print("Experimental import test only", args.output)


if __name__ == "__main__":
    main()
