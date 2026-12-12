"""Aggregate completed Phase 12 checks without recording test secrets."""

import gzip
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image
from stitchai_api.main import app

out = Path("outputs/phase12")
web = Path("apps/web")


def read(path):
    return json.loads(path.read_text())


def save(name, data):
    (out / (name + ".json")).write_text(json.dumps(data, indent=2) + "\n")


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


unit = read(Path(sys.argv[1]))
assert unit["success"] and unit["numPassedTests"] == unit["numTotalTests"]
save(
    "frontend_test_report",
    {
        "runner": "Vitest",
        "passed": unit["numPassedTests"],
        "failed": unit["numFailedTests"],
        "tests": [
            {k: t[k] for k in ("fullName", "status", "duration")}
            for suite in unit["testResults"]
            for t in suite["assertionResults"]
        ],
    },
)
assert read(web / "test-results/.last-run.json")["status"] == "passed"
api = read(Path("packages/shared-schemas/openapi.json"))
assert app.openapi() == api
generated = web / "src/contract.ts"
before = sha(generated)
subprocess.run(["npm", "run", "types"], cwd=web, check=True)
assert before == sha(generated)
operations = read(out / "integration_test_report.json")["operations"]
for operation in operations:
    method, path, _ = operation.split()
    assert any(
        re.fullmatch(re.sub(r"{[^}]+}", r"[^/]+", pattern), path)
        and method.lower() in verbs
        for pattern, verbs in api["paths"].items()
    ), operation
save(
    "api_contract_report",
    {
        "live_schema_matches": True,
        "regenerated_types_sha256": before,
        "paths": len(api["paths"]),
        "observed_method_route_status_combinations": len(operations),
        "observed_method_paths_matched": True,
    },
)
files = {}
for p in sorted((web / ".next/static").rglob("*.js")):
    data = p.read_bytes()
    assert not any(
        key in data
        for key in [
            b"STITCHAI_SERVICE_KEY",
            b"STUDIO_BROWSER_TEST",
            b"BEGIN PRIVATE KEY",
            b"postgresql+psycopg://",
        ]
    )
    files[str(p.relative_to(web))] = {
        "bytes": len(data),
        "gzip_bytes": len(gzip.compress(data, mtime=0)),
    }
bundle = {key: sum(r[key] for r in files.values()) for key in ("bytes", "gzip_bytes")}
save(
    "bundle_analysis",
    {
        "scope": "All emitted static JS chunks, including framework and fallback paths. Gzip per file. Not initial transfer size.",
        "total": bundle,
        "chunks": files,
    },
)
cases = read(out / "e2e_test_report.json")
bench = read(out / "simulator_performance.json")
assert (
    bench[0]["pixel_check"]
    and bench[0]["order"] == ["red", "blue", "red"]
    and bench[0]["stitches"] == 3
)
cases["N"] = (
    "Studio partial playback, component visibility tests and isolated Chromium per-event pixel check of 14 events, 3 stitches and red-blue-red order"
)
assert sorted(cases) == list("ABCDEFGHIJKLMNOPQR")
save("e2e_test_report", dict(sorted(cases.items())))
save(
    "security_test_report",
    {
        "identity": "Ephemeral local ES256 issuer, real API authorization",
        "browser_checks": {k: cases[k] for k in "BEJKLPQ"},
        "forbidden_server_markers_in_static_js": 0,
        "markers_checked": [
            "server key env name",
            "browser test password env name",
            "private key header",
            "psycopg URL prefix",
        ],
        "limitations": [
            "No hosted identity or storage",
            "Marker scan is not a full secret audit",
            "No independent penetration test",
        ],
    },
)
historical = (out / "historical.sha256").read_text().splitlines()
for line in historical:
    checksum, path = line.split("  ", 1)
    assert sha(Path(path)) == checksum, path
for p in out.glob("*.png"):
    with Image.open(p) as image:
        image.verify()
access = read(out / "accessibility_report.json")
summary = {
    "historical_files_verified": len(historical),
    "screenshots": len(list(out.glob("*.png"))),
    "frontend_tests": unit["numPassedTests"],
    "playwright_workflows": 1,
    "scenarios_including_renderer": len(cases),
    "axe_violations": {k: len(v["violations"]) for k, v in access.items()},
    "local_production_build": read(out / "frontend_performance.json"),
    "all_static_js": bundle,
    "isolated_renderer_fps": {r["events"]: round(r["fps"], 2) for r in bench[1:]},
}
save("benchmark_summary", summary)
save(
    "artifact_manifest",
    {
        p.name: {"bytes": p.stat().st_size, "sha256": sha(p)}
        for p in sorted(out.iterdir())
        if p.is_file() and p.name != "artifact_manifest.json"
    },
)
print(summary)
