"""Seed synthetic renderer workloads only, outside the API and worker packages."""

import json
import os
from pathlib import Path
from unittest.mock import patch

from benchmark_phase10 import synthetic
from workflow11 import Workflow

if os.environ.get("STITCHAI_ENV") != "test" or not os.getenv("STUDIO_BROWSER_TEST"):
    raise RuntimeError("disposable test services only")
root = Path(os.environ["STITCHAI_ROOT"])
w = Workflow()
links = {}
for n in [1000, 10000, 50000, 100000]:
    w.p = w.post("/projects", name=f"Synthetic {n}", workspace_id=w.w)["id"]
    w.project = "/projects/" + w.p
    w.version()
    payload = json.dumps(synthetic(n), separators=(",", ":")).encode()
    assert len(payload) <= w.s.artifact_bytes
    job = w.job(export=False)
    report = dict(
        machine="NOT_REQUESTED",
        quality="REVIEW",
        reason="Synthetic renderer workload only",
        warnings=[],
        regions=[],
        stage_ms={},
        physical="UNVERIFIED",
    )
    with patch(
        "stitchai_api.jobs.process",
        return_value=(report, {"simulation_scene.json": payload}),
    ):
        assert w.execute(job)["state"] == "SUCCEEDED"
    links[n] = job["id"]
(root / "scenes.json").write_text(json.dumps({"subject": str(w.user), "links": links}))
