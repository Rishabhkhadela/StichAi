"""Run with an isolated migrated test database, empty broker and STITCHAI_ENV=test."""

import json
import platform
import statistics
import sys
import time
from datetime import datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from benchmark_phase9 import cases
from PIL import Image, ImageDraw
from sqlalchemy import event
from stitchai_api.config import Design
from stitchai_api.jobs import reconcile
from stitchai_api.pipeline import canonical, machine, png
from stitchai_engine.simulation import load_scene
from workflow11 import Workflow, services

OUT = Path("outputs/phase11")


def dump(name, data):
    (OUT / (name + ".json")).write_text(json.dumps(data, indent=2, default=str) + "\n")


def artwork(name):
    im = Image.new("RGBA", (120, dict(running=3, straight=16).get(name, 60)), "red")
    draw = ImageDraw.Draw(im)
    if name == "multi":
        draw.rectangle((60, 0, 119, 59), fill="blue")
    if name == "islands":
        draw.rectangle((40, 0, 79, 59), fill=0)
    if name == "hole":
        draw.rectangle((40, 20, 79, 39), fill=0)
    if name == "white":
        draw.rectangle((0, 0, 119, 59), fill="white")
    if name == "corridor":
        draw.rectangle((30, 0, 89, 28), fill=0)
        draw.rectangle((30, 30, 89, 59), fill=0)
    if name in ("transparent", "rounded", "arc", "pointed", "lettering"):
        draw.rectangle((0, 0, 119, 59), fill=0)
        if name == "transparent":
            draw.rectangle((10, 10, 109, 49), fill="red")
        if name == "rounded":
            draw.rounded_rectangle((0, 0, 119, 17), 8, fill="red")
        if name == "pointed":
            draw.polygon([(0, 0), (119, 9), (0, 17)], fill="red")
        if name == "arc":
            draw.arc((0, 0, 119, 110), 180, 360, fill="red", width=12)
        if name == "lettering":
            draw.rectangle((0, 0, 119, 12), fill="red")
            draw.rectangle((55, 0, 67, 59), fill="red")
    if name in ("jpeg", "fragmented"):
        if name == "fragmented":
            for i in range(1, 119, 5):
                draw.line((i, 0, 119 - i, 59), fill="blue")
        buf = BytesIO()
        im.convert("RGB").save(buf, "JPEG", quality=65)
        return buf.getvalue()
    return png(im)


def cases11():
    for n in (
        "single",
        "multi",
        "running",
        "straight",
        "rounded",
        "rectangle",
        "hole",
        "islands",
        "layers",
        "transparent",
        "white",
        "jpeg",
        "fragmented",
        "corridor",
        "arc",
        "pointed",
        "lettering",
        "hoop",
        "review",
        "repeat",
    ):
        opts = {
            "layers": {"underlays": ["EDGE_WALK", "TATAMI"]},
            "rectangle": {"strategy": "tatami"},
            "arc": {"strategy": "satin"},
            "hoop": {"hoop_width": 5},
            "review": {"compensation_mm": 0.5},
        }.get(n, {})
        quality = (
            "UNSUPPORTED"
            if n in ("arc", "pointed", "lettering")
            else "REVIEW"
            if n in ("review", "corridor")
            else "PENDING"
            if n == "fragmented"
            else "SUPPORTED"
        )
        yield n, artwork("multi" if n == "review" else n), opts, quality


def rss():
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    w = Workflow()
    report = []
    errors = []
    dump("openapi", w.app.openapi())

    def record(n, kind, expected, actual, started, **extra):
        expected_machine = (
            "EXPORTED"
            if n
            in (
                "single",
                "straight",
                "rectangle",
                "transparent",
                "white",
                "jpeg",
                "repeat",
                "duplicate",
            )
            else None
            if n in ("invalid", "oversized", "cross workspace")
            else "PENDING"
            if n == "queue interruption"
            else "REJECTED"
        )
        extra.setdefault("machine", None)
        extra.setdefault("artifacts", [])
        extra.setdefault("stage_ms", None)
        extra.setdefault("stitches", None)
        extra.setdefault("warnings", [])
        extra.setdefault("failure", None)
        extra.setdefault("determinism", None)
        report.append(
            dict(
                name=n,
                input=kind,
                expected=expected,
                actual=actual,
                expected_machine=expected_machine,
                match=expected == actual and expected_machine == extra["machine"],
                seconds=time.perf_counter() - started,
                process_high_water_kib=rss(),
                **extra,
            )
        )
        print(n, expected, actual, extra.get("failure"), flush=True)

    for n, data, opts, quality in cases11():
        t = time.perf_counter()
        w.user = uuid4()
        w.w = w.post("/workspaces", name="test")["id"]
        w.p = w.post("/projects", name="test", workspace_id=w.w)["id"]
        w.project = "/projects/" + w.p
        w.version(data, **opts)
        j = w.job()
        job = w.execute(j)
        base = "/jobs/" + j["id"]
        results = w.get(base + "/results") if job["state"] == "SUCCEEDED" else {}
        arts = w.get(base + "/artifacts") if results else []
        hashes = {x["name"]: x["sha256"] for x in arts}
        if n == "single":
            first = hashes
            for label, obj in [
                ("job_request", w.request),
                ("job_response", job),
                ("job_events", w.get(base + "/events")),
                ("validation_response", results),
                (
                    "export_response",
                    w.call(
                        "/versions/" + w.v + "/exports",
                        "POST",
                        headers={"Idempotency-Key": "sample"},
                    ).json(),
                ),
            ]:
                dump("sample_" + label, obj)
            w.post(
                "/jobs/"
                + json.loads((OUT / "sample_export_response.json").read_text())["id"]
                + "/cancel"
            )
        if n == "review":
            dump("sample_review_response", results)
        if n in (
            "single",
            "review",
            "hoop",
            "hole",
            "lettering",
            "rounded",
            "corridor",
        ):
            folder = OUT / n
            folder.mkdir(exist_ok=True)
            (folder / "source.png").write_bytes(data)
            for a in arts:
                b = w.call("/artifacts/" + a["id"] + "/download").content
                assert sha256(b).hexdigest() == a["sha256"]
                (folder / a["name"]).write_bytes(b)
        record(
            n,
            "HTTP JPEG" if data[:2] == b"\xff\xd8" else "HTTP PNG",
            ["FAILED" if n == "fragmented" else "SUCCEEDED", quality],
            [job["state"], job["quality"]],
            t,
            machine=job["machine"],
            artifacts=hashes,
            stage_ms=results.get("stage_ms"),
            stitches=results.get("stitches"),
            warnings=results.get("warnings"),
            failure=job["error"] or results.get("reason"),
            determinism={k: first[k] == hashes.get(k) for k in first}
            if n == "repeat"
            else None,
        )
    for n, _, doc, prof in cases():
        if n in ("near-hole", "red-blue-red"):
            t = time.perf_counter()
            folder = OUT / n
            folder.mkdir(exist_ok=True)
            files = {"design.stai": canonical(doc)}
            status, why = machine(doc, Design(), w.s, files)
            for key, data in files.items():
                (folder / key).write_bytes(data)
            scene = load_scene(stai=folder / "design.stai")
            scene["export_status"] = status.lower()
            (folder / "simulation_scene.json").write_bytes(canonical(scene))
            dump(n + "/rejection", dict(reason=why, status=status))
            record(
                n,
                "native integration",
                ["SUCCEEDED", "SUPPORTED"],
                ["SUCCEEDED", doc["status"].upper()],
                t,
                machine=status,
                failure=why,
                artifacts=sorted(p.name for p in folder.iterdir()),
                stitches=scene["stats"]["penetrations"],
                warnings=scene["warnings"],
            )
        if n == "red-blue-red":
            break
    for name, b, status in [
        ("invalid", b"<html>", 422),
        ("oversized", bytes(w.s.max_upload_bytes + 1), 413),
    ]:
        t = time.perf_counter()
        err = w.call(w.project + "/uploads", "POST", content=b, expected=status).json()
        errors.append(err)
        record(
            name,
            "upload",
            ["HTTP " + str(status), None],
            ["HTTP " + str(status), None],
            t,
            failure=err["code"],
        )
    t = time.perf_counter()
    j = w.job()
    cancel = w.post("/jobs/" + j["id"] + "/cancel")
    record(
        "cancel",
        "queued",
        ["CANCELLED", "PENDING"],
        [cancel["state"], cancel["quality"]],
        t,
        machine=cancel["machine"],
    )
    t = time.perf_counter()
    j = w.duplicate()

    def lost(id, number):
        raise ConnectionError

    reconcile(w.db, lost)
    queued = w.get("/jobs/" + j["id"])
    record(
        "queue interruption",
        "injected broker error",
        ["QUEUED", "PENDING"],
        [queued["state"], queued["quality"]],
        t,
        machine=queued["machine"],
    )
    t = time.perf_counter()
    job = w.execute(j)
    base = "/jobs/" + j["id"]
    files = w.get(base + "/artifacts")
    detail = w.get(base + "/results")
    record(
        "duplicate",
        "concurrent HTTP",
        ["SUCCEEDED", "SUPPORTED"],
        [job["state"], job["quality"]],
        t,
        machine=job["machine"],
        artifacts=[a["name"] for a in files],
        stage_ms=detail["stage_ms"],
        stitches=detail["stitches"],
        warnings=detail["warnings"],
    )
    t = time.perf_counter()
    old = w.user
    w.user = uuid4()
    err = w.call("/artifacts/" + files[0]["id"] + "/download", expected=404).json()
    w.user = old
    errors.append(err)
    record(
        "cross workspace",
        "authenticated GET",
        ["HTTP 404", None],
        ["HTTP 404", None],
        t,
        failure=err["code"],
    )
    t = time.perf_counter()
    j = w.job()
    save = w.store.save

    def fault(k, b, m):
        if k.endswith(".dst"):
            raise OSError
        return save(k, b, m)

    w.store.save = fault
    w.execute(j)
    job = w.execute(j)
    w.store.save = save
    w.call("/jobs/" + j["id"] + "/artifacts", expected=409)
    record(
        "storage failure",
        "injected write failure",
        ["FAILED", "PENDING"],
        [job["state"], job["quality"]],
        t,
        failure=job["error"],
        machine=job["machine"],
        artifacts=[],
    )
    dump("sample_error_responses", errors)
    dump("benchmark_summary", report)
    dump("pipeline_stage_timings", {r["name"]: r.get("stage_ms") for r in report})
    load()


def load():
    w = Workflow()
    queries = []

    @event.listens_for(w.db.kw["bind"], "after_cursor_execute")
    def count(*args):
        queries.append(1)

    import psutil

    samples = []
    batches = []
    w.version(artwork("straight"))
    with services() as (worker, dispatcher):
        w.get("/ready")
        for size in (1, 2, 5, 10):
            t = time.perf_counter()
            queue = [w.job() for i in range(size)]
            jobs = []
            while queue:
                assert time.perf_counter() - t < 90
                samples.extend(
                    p.memory_info().rss for p in psutil.Process(worker.pid).children()
                )
                w.get("/health")
                for j in queue[:]:
                    path = "/jobs/" + j["id"]
                    job = w.get(path)
                    if job["state"] in ("FAILED", "SUCCEEDED"):
                        assert job["state"] == "SUCCEEDED" and job["number"] == 1
                        detail = w.get(path + "/results")
                        events = w.get(path + "/events")
                        artifacts = w.get(path + "/artifacts")
                        assert len({a["name"] for a in artifacts}) == len(artifacts)
                        jobs.append(
                            dict(
                                wait_ms=(
                                    datetime.fromisoformat(events[1]["created"])
                                    - datetime.fromisoformat(events[0]["created"])
                                ).total_seconds()
                                * 1000,
                                start=events[1]["created"],
                                end=events[-1]["created"],
                                processing_ms=detail["duration_ms"],
                                publish_ms=detail["publication_ms"],
                                stage_ms=detail["stage_ms"],
                            )
                        )
                        queue.remove(j)
                time.sleep(0.08)
            batches.append(
                dict(submitted=size, seconds=time.perf_counter() - t, jobs=jobs)
            )

        memory = [p.memory_info().rss for p in psutil.Process(worker.pid).children()]
        print("load", memory, flush=True)
    dump(
        "resource_usage",
        dict(
            platform=platform.platform(),
            cpu=next(
                x
                for x in Path("/proc/cpuinfo").read_text().splitlines()
                if x.startswith("model name")
            ),
            python=sys.version,
            worker_children_rss_bytes_after_load=memory,
            sampled_max_child_rss_bytes=max(samples),
            driver_high_water_kib=rss(),
            ram_bytes=psutil.virtual_memory().total,
        ),
    )
    dump("worker_performance", batches)
    for i in range(10):
        w.post("/projects", name="load", workspace_id=w.w)
        w.call(w.project + "/uploads", "POST", content=artwork("single"))
    dump(
        "api_performance",
        dict(
            api_sql_statements=len(queries),
            metrics={
                k: dict(
                    n=len(v),
                    p95_ms=sorted(v)[int(0.95 * len(v) + 0.9999) - 1],
                    median_ms=statistics.median(v),
                    max_ms=max(v),
                )
                for k, v in w.latency.items()
            },
        ),
    )


if __name__ == "__main__":
    main()
