"""Separate engineering-only CLI. Never publishes to Studio or replaces a job."""

import argparse
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from .controller import PROFILES, WARNING, prepare
from .machine_export import Profile
from .stai import canonical, read_json, stored, verification_scope


def package(source, profile, limits, candidate):
    """Files of one controller test by name. The DST comes last."""
    doc, changes, (data, decoded, steps, chart, report) = candidate
    manifest = dict(
        report,
        source=source["sha256"],
        native=doc["sha256"],
        changes=changes,
        geometry_limits=asdict(limits),
        qualified=False,
    )
    files = {
        name: stored(item) if item is doc else canonical(item)
        for name, item in (
            ("experimental.stai", doc),
            ("decoded.json", decoded),
            ("thread_chart.json", chart),
            ("record_map.json", steps),
            ("experimental.json", manifest),
        )
    }
    text = profile + "\n" + report["settings"] + "\n" + WARNING + "\n"
    files["READ-FIRST.txt"] = text.encode()
    files["EXPERIMENTAL-" + profile + ".dst"] = data
    return files


def save(destination, source, profile, limits, candidate):
    files = package(source, profile, limits, candidate)
    destination.mkdir(parents=True, exist_ok=False)
    with TemporaryDirectory(dir=destination) as stage:
        root = Path(stage)
        for name, content in files.items():
            (root / name).write_bytes(content)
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
