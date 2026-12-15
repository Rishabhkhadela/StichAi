"""Immutable region editor and bounded routing regressions."""

import json
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError
import diagnose_local
from benchmark_phase8 import references
from services.local import standalone as studio
from stitchai_api.config import Design, Problem
from stitchai_api.pipeline import process
from stitchai_engine import sequencing as route
from stitchai_engine.dst_reader import decode
from stitchai_engine.stai import verify, parse
from stitchai_engine.grid_planning import compile_planned
from stitchai_engine.machine_export import Profile


def source(key):
    return Path("datasets/evaluation/development", key + ".png").read_bytes()


@pytest.mark.parametrize(
    "bad",
    [
        dict(strategy="satin", satin_spacing=0.29),
        dict(strategy="satin", satin_spacing=0.81),
        dict(strategy="running", running_length=float("nan")),
        dict(strategy="tatami", tatami_angle=180),
        dict(strategy="running", foundation="EDGE_WALK"),
        dict(strategy="tatami", foundation="ZIGZAG"),
        dict(strategy="auto", running_length=1),
        dict(strategy="auto", thread="123456"),
        dict(strategy="tatami", parent="invented"),
        dict(strategy="auto", tatami_angle=0),
    ],
)
def test_region_units(bad):
    with pytest.raises(ValidationError):
        studio.Options(**bad)


def build(key="single", settings=None):
    cfg = settings or Design(size=192)
    report, files = process(source(key), cfg, studio.limits())
    return studio.editing_record(cfg, report, files), files


def revision(row, options):
    return studio.Revision(
        size=192,
        parent="a" * 32,
        change={},
        source_palette=row["threads"],
        overrides={row["regions"][0]["region"]: options},
    )


@pytest.mark.parametrize(
    "key,strategy,parameter,value",
    [
        ("single", "tatami", "tatami_angle", 90),
        ("running", "running", "running_length", 1.5),
        ("straight", "satin", "satin_spacing", 0.45),
    ],
)
def test_explicit_region(key, strategy, parameter, value):
    initial, _ = build(key)
    cfg = revision(initial, dict(strategy=strategy, **{parameter: value}))
    edited, files = build(key, cfg)
    d = verify(parse(files["design.stai"]))
    assert d["plans"][0]["strategy"] == strategy
    assert (
        edited["regions"][0]["options"][parameter] == value
        and initial["settings"] != edited["settings"]
    )
    assert edited["source"] == initial["source"] and edited["quality"] == "SUPPORTED"
    if edited["dst"]:
        binary, read, *_ = compile_planned(d, Profile())
        assert decode(binary) == read and binary == files["design.dst"]


def test_no_old_export_and_stale_region():
    initial, prior = build()
    assert initial["dst"]
    cfg = revision(initial, dict(strategy="running"))
    result, files = build(settings=cfg)
    assert (
        result["quality"] == "UNSUPPORTED"
        and result["dst"] is None
        and "design.dst" not in files
    )
    assert prior["design.dst"] and result["regeneration"] == "full"
    with pytest.raises(Problem, match="STALE_REGION_SELECTION"):
        build("multi", cfg)


def test_palette_and_mandatory_cuts():
    row, _ = build("multi")
    other = row["regions"][1]
    rgb = "#" + bytes(row["threads"][other["thread"]]).hex()
    cfg = revision(row, dict(strategy="auto", thread=rgb))
    result, files = build("multi", cfg)
    assert result["regions"][1] == other
    assert len(result["threads"]) == 2 and len(result["order"]) >= 2
    assert sum(r["cuts"] for r in result["regions"]) > 0
    assert "design.dst" not in files and result["source"] == row["source"]
    assert result["regions"][0]["source_rgb"] == row["regions"][0]["source_rgb"]


def test_version_and_local_security(tmp_path):
    store = studio.Store(tmp_path)
    with TestClient(
        studio.create_local(store, "test", 8765),
        base_url="http://127.0.0.1:8765",
        client=("127.0.0.1", 4321),
    ) as c:
        url = "/api/jobs/" + "a" * 32 + "/edit"
        assert c.post(url).status_code == 401
        c.headers["authorization"] = "Bearer test"
        assert c.post(url, headers={"origin": "https://example.org"}).status_code == 403
        assert c.post(url, content=b"x" * 4097).status_code == 413
        assert c.post(url, json={"region": "a", "parent": "b"}).status_code == 422


def test_immutable_parent_and_hash_fence(tmp_path):
    from fastapi import HTTPException

    store = studio.Store(tmp_path)
    cfg = Design(size=192)
    job = store.enqueue("test", source("single"), cfg)
    key = job["id"]
    result, files = build(settings=studio.settings_model(job["config"]))
    files["editing.json"] = json.dumps(result).encode()
    root = tmp_path / (key + ".out")
    root.mkdir()
    hashes = {}
    for f, b in files.items():
        if f in studio.PUBLIC:
            (root / f).write_bytes(b)
            hashes[f] = studio.digest(b)
    store.sql(
        "update jobs set status='done',result=? where id=?",
        (json.dumps(dict(files=hashes, machine="EXPORTED")), key),
    )
    edit = studio.Edit(
        region=result["regions"][0]["region"],
        expected=result["native"],
        options=dict(strategy="tatami", tatami_angle=90),
    )
    for bad in [dict(region="unknown"), dict(expected="b" * 64)]:
        with pytest.raises(HTTPException):
            store.edit(key, edit.model_copy(update=bad))
    child = store.edit(key, edit)
    assert child["id"] != key and child["project"] == job["project"]
    assert studio.settings_model(child["config"]).parent == key
    assert store.read(key, "design.dst") == files["design.dst"]
    with pytest.raises(HTTPException):
        store.read(child["id"], "design.dst")


@pytest.mark.parametrize(
    "direct,weights", [(False, (1, 1)), (True, (4, 0.25)), (False, (0, 0))]
)
def test_pruned_ranking_matches_exhaustive(direct, weights):
    single, colors = references()
    cfg = route.SequencingConfig(
        direct=direct, travel_weight=weights[0], stitched_weight=weights[1]
    )
    for plans in [[single], colors]:
        actual = route.sequence(plans, cfg)

        def exhaustive(choices, prev, nodes, pos, cfg):
            scored = []
            for _, rank, i, key, rev, pt in choices:
                t = route.transition(prev, nodes[key], pos, pt, cfg, scoring=True)
                weight = (
                    cfg.stitched_weight
                    if t["kind"] in ("hidden", "connector")
                    else cfg.travel_weight
                )
                scored.append(
                    (
                        t["distance"] * weight
                        + cfg.trim_weight * t["trim"]
                        + cfg.color_weight * t["color_change"],
                        rank,
                        i,
                        key,
                        rev,
                    )
                )
            return min(scored)

        with patch.object(route, "rank_entries", exhaustive):
            expected = route.sequence(plans, cfg)
        assert actual == expected and actual["status"] != "invalid"


def test_lower_bound_and_order_reuse():
    row, _ = references()
    cfg = route.SequencingConfig()
    nodes, *_ = route.read_inputs([row], cfg, {})
    key = next(iter(nodes))
    candidates = [(x, i, 0, key, False, (x, 0)) for i, x in enumerate([1, 3, 5])]
    with patch.object(route, "transition", wraps=route.transition) as test:
        assert route.rank_entries(candidates, None, nodes, (0, 0), cfg)[0] == 1
        assert test.call_count == 1
    assert all(n.visibility == {} for n in nodes.values())
    assert (
        route.read_inputs([row], cfg, {})[0][key].visibility
        is not nodes[key].visibility
    )


def test_diagnostic_allowlist(monkeypatch):
    monkeypatch.setenv("STITCHAI_SESSION", "PrivateTOKEN")
    with patch.object(
        diagnose_local.subprocess,
        "run",
        return_value=type("Stub", (), {"stdout": "C:/users/private 22.0.0"}),
    ):
        r = diagnose_local.measure()
    assert r["node"] is None and r["npm"] is None
    assert "private" not in json.dumps(r).lower() and r["native_windows"] != "PASS"
