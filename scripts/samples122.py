"""Build review packs from validated exports and two separate analytic controls."""

import json, hashlib, shutil
from pathlib import Path
from shapely.geometry import box
from benchmark_phase9 import line
from benchmark_phase8 import references
from stitchai_engine.stai import make_document, canonical, parse, verify
from stitchai_engine.machine_export import Profile, write_export
from stitchai_engine.grid_planning import capability, compile_planned
from stitchai_engine.dst_reader import decode


def build(out, *, strict_only=False):
    records = []
    for name in [
        "running",
        "straight",
        "arc",
        "rounded",
        "single",
        "protected-hole",
        "experimental-multicolor",
    ]:
        if strict_only and name == "experimental-multicolor":
            continue
        path = out / "sewout" / name
        path.mkdir(parents=True, exist_ok=True)
        profile = Profile()
        if name in ("protected-hole", "experimental-multicolor"):
            if name == "protected-hole":
                g = box(-4, -3, 4, 3).difference(box(-1, -1, 1, 1))
                doc = line("ring", [(-3, -2), (3, -2), (3, 2), (-3, 2), (-3, -2)], g)
            else:
                _, colors = references()
                doc = make_document(
                    "two colors",
                    colors[:2],
                    threads={"red": [220, 10, 10], "blue": [20, 20, 200]},
                )
                profile = Profile(trim="three-jump")
            result = write_export(doc, path, profile, False)
            assert result["status"] == "exported", result
            shutil.copy(path / "original_geometry.svg", path / "source.svg")
            (path / "machine_profile.json").write_bytes(canonical(capability(profile)))
        else:
            src = out / "regression" / name
            for f in src.iterdir():
                if f.name in [
                    "design.stai",
                    "source.png",
                    "design.dst",
                    "machine_profile.json",
                    "thread_chart.csv",
                    "thread_chart.json",
                    "validation.json",
                    "quantization.json",
                    "realistic.png",
                    "technical.png",
                    "export_validation.json",
                    "quantization_overlay.svg",
                ]:
                    shutil.copy(f, path / f.name)
        doc = verify(parse((path / "design.stai").read_bytes()))
        blob = (path / "design.dst").read_bytes()
        data, decoded, steps, _, stats = compile_planned(doc, profile)
        assert data == blob and decoded == decode(blob)
        for index in stats["trim_record_starts"]:
            assert decoded["rows"][index : index + 3] == [
                ("JUMP", 2, -2),
                ("JUMP", -4, 4),
                ("JUMP", 2, -2),
            ]
            assert decoded["points"][index] == decoded["points"][index + 3]
        (path / "independent_decode.json").write_bytes(canonical(decoded))
        b = doc["source_bounds_mm"]
        record = dict(
            example=name,
            source_dimensions_mm=[b[2] - b[0], b[3] - b[1]],
            hoop_mm=[profile.width, profile.height],
            trim=profile.trim,
            experimental=profile.trim != "reject",
            digital="verified",
            physical="PENDING",
            approved=False,
            operator=None,
            machine=None,
            firmware=None,
            thread=None,
            needle=None,
            fabric=None,
            stabilizer=None,
            defects=[],
            photographs=[],
            dst_sha256=hashlib.sha256(data).hexdigest(),
            statistics=stats,
        )
        (path / "operator_record.json").write_text(json.dumps(record, indent=2))
        shutil.copy("docs/PHYSICAL_SEWOUT_TEST_PLAN.md", path / "instructions.md")
        records.append(record)
    (out / "physical_validation_manifest.json").write_text(
        json.dumps(records, indent=2)
    )
    (out / "sewout" / "README.md").write_text("""# Operator review
All trials require a qualified operator. Physical approval is pending. Read each checklist, confirm clearance for all jumps, verify the thread order and complete operator_record.json with settings, photographs and defects. The two small analytic controls use source.svg. The other examples use actual raster inputs. The experimental multicolor control contains three-jump markers with zero net displacement. It is separate from the strict benchmark. Verify machine and firmware support before any trial. Generic readers and machines may leave the thread attached.
""")


if __name__ == "__main__":
    build(Path("outputs/phase12.2"))
