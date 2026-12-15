import pstats, cProfile, json, sys
from pathlib import Path
from stitchai_api.pipeline import process
from stitchai_api.config import Design, Settings

O = Path("outputs/phase12.7")
source = Path("outputs/phase12.6")
out = {}
for name in (
    "single",
    "arc",
    "multi",
    "glyph-O",
    "Cloud",
    "lower-a",
    "Moon",
    "holes-2",
    "upper-U",
    "rook",
):
    f = next(source.glob("*/" + name + "/case.json"))
    row = json.loads(f.read_bytes())
    data = next(f.parent.glob("source.*")).read_bytes()
    d = Design(**row["config"])
    s = Settings()
    p = cProfile.Profile()
    report, files = p.runcall(process, data, d, s)
    vals = {}
    for (file, line, k), (nc, cc, own, cum, _) in pstats.Stats(p).stats.items():
        if k in (
            "verify",
            "sequence",
            "compile_export",
            "decode",
            "canonical",
            "segment_image",
            "render",
            "read_inputs",
            "bridge_order",
            "replay",
            "vectorize_segmentation",
            "compile_planned",
            "_process",
            "generate_tatami",
            "alternative",
            "search",
        ):
            vals[Path(file).name + ":" + k] = dict(
                calls=cc, own_ms=round(own * 1000, 2), inclusive_ms=round(cum * 1000, 2)
            )
    out[name] = dict(
        functions=vals, stages=report["stage_ms"], machine=report["machine"]
    )
    print(
        name,
        vals.get("sequencing.py:sequence"),
        vals.get("bridges.py:bridge_order"),
        flush=True,
    )
    (O / (sys.argv[1] + "-profile.json")).write_text(json.dumps(out, indent=2))
