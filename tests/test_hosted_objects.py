"""Object versions behind the hosted API: jobs, edits, candidates and approvals."""

import io
import json
import zipfile
from uuid import UUID, uuid4

import pytest
from pale_artwork import pale
from PIL import Image, ImageDraw
from sqlalchemy import select
from stitchai_api import db as d
from stitchai_api import editing
from stitchai_api.config import Design, Problem
from stitchai_api.jobs import OBJECT_STAGES, STAGES, Progress
from stitchai_engine.controller import compile_controller
from stitchai_engine.machine_export import Profile
from stitchai_engine.object_graph import ObjectGraph
from stitchai_engine.stai import canonical, parse
from workflow11 import Workflow


def drawing(specks=2):
    """A frame with a vine in front, a dot, and marks below one stitch."""
    k = 4
    im = Image.new("RGB", (240 * k, 140 * k), "white")
    pen = ImageDraw.Draw(im)
    pen.rectangle([20 * k, 56 * k, 220 * k, 82 * k], fill=(30, 45, 105))
    pen.line([60 * k, 14 * k, 70 * k, 126 * k], fill=(200, 150, 60), width=11 * k)
    pen.ellipse([150 * k, 92 * k, 190 * k, 132 * k], fill=(190, 25, 49))
    for n in range(specks):
        x, y = 228 - 40 * n, 20
        pen.rectangle([x * k, y * k, (x + 2) * k, (y + 2) * k], fill=(190, 25, 49))
    out = io.BytesIO()
    im.resize((240, 140), Image.Resampling.LANCZOS).save(out, "PNG")
    return out.getvalue()


OBJECTS = dict(width_mm=60, size=256, interpretation="objects")


class Finished:
    """A finished job and its files."""

    def __init__(self, w, version=None, **config):
        self.w = w
        if version is None:
            w.version(drawing(), **{**OBJECTS, **config})
        else:
            w.v = version
        self.job = w.execute(w.job())
        assert self.job["state"] == "SUCCEEDED", self.job
        self.path = "/jobs/" + self.job["id"]
        self.files = {f["name"]: f for f in w.get(self.path + "/artifacts")}
        self.native = self.files["design.stai"]["sha256"]

    def read(self, name, **kw):
        return self.w.call(f"/artifacts/{self.files[name]['id']}/download", **kw)

    def json(self, name):
        return self.read(name).json()


def test_progress_never_falls():
    for mode, names in (
        ("regions", STAGES),
        ("objects", OBJECT_STAGES),
        ("auto", [*STAGES, *OBJECT_STAGES]),
        # Auto may stop the first way at any point.
        ("auto", [*STAGES[:4], *OBJECT_STAGES]),
    ):
        progress = Progress(mode)
        seen = [progress.at(n) for n in names]
        assert seen == sorted(seen) and 1 <= seen[0] and seen[-1] < 100
    assert Progress("regions").at("publishing") == 5 + 8 * (len(STAGES) - 1)


def test_unused_settings_keep_the_saved_form():
    """Versions saved before the object settings existed keep their exact hash."""
    plain = Design(width_mm=42).model_dump()
    for name in ("interpretation", "artwork", "crop", "exclude", "controller"):
        assert name not in plain
    assert "object_revisions" not in plain
    assert Design(**plain) == Design(width_mm=42)
    kept = Design(interpretation="objects", crop=(1, 2, 30, 40)).model_dump()
    assert kept["interpretation"] == "objects"
    assert Design(**json.loads(canonical(kept))).crop == (1, 2, 30, 40)


def test_places_of_a_proposal_are_accepted_alone():
    edits = [dict(op="a"), dict(op="b"), dict(op="c")]
    offer = dict(
        key="k",
        title="Open lines",
        edits=edits,
        details=[dict(edits=[0, 1]), dict(edits=[2])],
    )
    review = dict(proposals=[offer])
    assert editing.accepted(review, "k") == ("Open lines", edits)
    title, chosen = editing.accepted(review, "k", [1])
    assert title == "Open lines: 1 of 2 places" and chosen == [dict(op="c")]
    assert editing.accepted(review, "k", [0, 0])[1] == edits[:2]
    for key, places in (("x", None), ("k", [2]), ("k", [-1]), ("k", [])):
        with pytest.raises(Problem, match="PROPOSAL_NOT_FOUND"):
            editing.accepted(review, key, places)


def test_an_object_job_through_the_hosted_path(w):
    one = Finished(w)
    events = w.get(one.path + "/events")
    percent = [e["progress"] for e in events]
    assert percent == sorted(percent) and percent[-1] == 100
    stages = [e["stage"] for e in events]
    assert set(OBJECT_STAGES) <= set(stages)
    assert len(stages) == len(set(stages))
    for name in ("object_graph.json", "review.json", "source_audit.json"):
        assert one.files[name]["sha256"]
    report = w.get(one.path + "/results")
    assert report["interpretation"]["used"] == "objects"
    rows = {m["profile"]: m for m in report["machines"]}
    assert rows["generic-dst-1"]["level"] == "strict"
    tests = [m for m in report["machines"] if m["level"] == "experimental"]
    assert len(tests) == 3
    # An incomplete design is no candidate for any machine.
    if report["quality"] != "SUPPORTED":
        assert {m["status"] for m in tests} == {"NOT_POSSIBLE"}
        assert "design.dst" not in one.files


def test_auto_keeps_the_region_result(w):
    w.version(interpretation="auto")
    job = w.execute(w.job())
    assert (job["state"], job["machine"]) == ("SUCCEEDED", "EXPORTED")
    percent = [e["progress"] for e in w.get("/jobs/" + job["id"] + "/events")]
    assert percent == sorted(percent)
    report = w.get("/jobs/" + job["id"] + "/results")
    assert report.get("interpretation", {}).get("used") != "objects"


def test_one_place_is_accepted_and_then_approved(w):
    one = Finished(w)
    review = one.json("review.json")
    offer = next(p for p in review["proposals"] if p["key"] == "grow_marks")
    assert len(offer["details"]) == 2
    path = one.path + "/proposals/grow_marks"
    good = dict(accepted=True, expected=one.native)
    # Only an explicit yes for exactly these stitches counts.
    for body, code in (
        (dict(good, accepted=False), 422),
        (dict(expected=one.native), 422),
        (dict(good, edits=[]), 422),
        (dict(good, places=[]), 422),
        (dict(good, expected="0" * 64), 409),
        (dict(good, places=[7]), 404),
    ):
        w.call(path, "POST", json=body, expected=code)
    w.call(one.path + "/proposals/none", "POST", json=good, expected=404)

    part = w.post(path, **good, places=[0])
    assert part["parent_id"] == one.job["version_id"]
    assert part["change"]["job"] == one.job["id"] and part["change"]["places"] == [0]
    assert [len(r["edits"]) for r in part["config"]["object_revisions"]] == [1]
    two = Finished(w, part["id"])
    left = two.json("review.json")["proposals"]
    assert [len(p["details"]) for p in left if p["key"] == "grow_marks"] == [1]
    # The version it came from has not changed.
    assert one.json("review.json") == review

    whole = w.post(path, **good)
    three = Finished(w, whole["id"])
    assert three.job["quality"] == "SUPPORTED"
    state = w.get(three.path + "/approval")
    assert (state["required"], state["approved"]) == (True, False)
    three.read("design.stai")
    yes = dict(approved=True, expected=three.native)
    for body, code in (
        (dict(yes, expected=one.native), 409),
        (dict(approved=True), 422),
    ):
        w.call(three.path + "/approval", "POST", json=body, expected=code)
    assert w.post(three.path + "/approval", **yes)["approved"]
    assert not w.post(three.path + "/approval", **dict(yes, approved=False))["approved"]
    with w.db() as db:
        rows = db.scalars(select(d.VersionApproval).order_by(d.VersionApproval.created))
        assert [r.approved for r in rows if str(r.job_id) == three.job["id"]] == [
            True,
            False,
        ]
        actions = db.scalars(select(d.AuditEvent.action)).all()
        assert {"approve", "withdraw_approval"} <= set(actions)


def test_edits_come_only_from_published_objects(w):
    one = Finished(w)
    graph = ObjectGraph.from_dict(one.json("object_graph.json"))
    key = next(o.id for o in graph.active if o.kind == "fill" or o.kind == "column")
    edit = dict(op="set_spacing", object=key, spacing_mm=0.5)
    forged = dict(
        source_id=w.src["id"],
        config=dict(
            OBJECTS, object_revisions=[dict(parent_sha256=graph.sha256, edits=[edit])]
        ),
    )
    w.call(w.project + "/versions", "POST", json=forged, expected=422)
    path = one.path + "/objects"
    good = dict(edits=[edit], expected=one.native)
    w.call(path, "POST", json=dict(good, expected="1" * 64), expected=409)
    for bad in (
        [dict(edit, object="nothing")],
        [dict(edit, spacing_mm=9)],
        [dict(op="run_code", object=key)],
        [],
        [{}],
    ):
        w.call(path, "POST", json=dict(good, edits=bad), expected=422)
    child = w.post(path, **good)
    assert child["config"]["object_revisions"][0]["parent_sha256"] == graph.sha256

    # Edits follow into other settings, but never into another reading.
    base = dict(source_id=w.src["id"], keep_edits_from=child["id"])
    other = w.post(w.project + "/versions", **base, config=dict(OBJECTS, fabric="dark"))
    assert other["config"]["object_revisions"] == child["config"]["object_revisions"]
    assert other["parent_id"] == child["id"]
    wide = dict(base, config=dict(OBJECTS, width_mm=61))
    w.call(w.project + "/versions", "POST", json=wide, expected=409)
    lost = dict(base, keep_edits_from=str(uuid4()), config=OBJECTS)
    w.call(w.project + "/versions", "POST", json=lost, expected=404)
    done = Finished(w, child["id"])
    after = ObjectGraph.from_dict(done.json("object_graph.json"))
    assert after.get(key).intent.spacing_mm == 0.5


def test_candidates_are_new_versions(w):
    one = Finished(w)
    path = one.path + "/candidates"
    small = w.post(path, mode="optimized", expected=one.native)
    assert small["config"]["width_mm"] == 60 and small["change"]["kind"] == "optimized"
    review = one.json("review.json")
    large = w.post(path, mode="enlarged", expected=one.native)
    assert large["config"]["width_mm"] == review["larger"]["width_mm"] > 60
    assert "object_revisions" not in large["config"]
    assert large["parent_id"] == one.job["version_id"]
    for body, code in (
        (dict(mode="enlarged", width_mm=50, expected=one.native), 404),
        (dict(mode="enlarged", width_mm=900, expected=one.native), 422),
        (dict(mode="merge_colors", expected=one.native), 422),
        (dict(mode="optimized", expected="0" * 64), 409),
    ):
        w.call(path, "POST", json=body, expected=code)
    assert len(w.get(w.project + "/versions")) == 3


def test_object_routes_keep_tenants_and_roles_apart(w):
    one = Finished(w)
    owner = w.user
    w.user = uuid4()
    calls = (
        ("/objects", dict(edits=[dict(op="x")], expected=one.native)),
        ("/proposals/grow_marks", dict(accepted=True, expected=one.native)),
        ("/candidates", dict(mode="optimized", expected=one.native)),
        ("/approval", dict(approved=True, expected=one.native)),
    )
    for name, body in calls:
        w.call(one.path + name, "POST", json=body, expected=404)
    w.call(one.path + "/approval", expected=404)
    with w.db.begin() as db:
        uid = db.scalar(select(d.UserProfile.id).filter_by(subject=w.user))
        db.add(d.WorkspaceMember(user_id=uid, workspace_id=UUID(w.w), role="viewer"))
    for name, body in calls:
        w.call(one.path + name, "POST", json=body, expected=403)
    assert w.get(one.path + "/approval")["approved"] is False
    # A member may change objects. Only an owner or admin approves them.
    with w.db.begin() as db:
        db.scalar(select(d.WorkspaceMember).filter_by(user_id=uid)).role = "member"
    name, body = calls[1]
    assert w.post(one.path + name, **body)["parent_id"]
    name, body = calls[3]
    w.call(one.path + name, "POST", json=body, expected=403)
    # Another tenant cannot build on this version in a project of its own.
    w.user = uuid4()
    mine = w.post("/workspaces", name="mine")["id"]
    p = w.post("/projects", name="mine", workspace_id=mine)["id"]
    src = w.call(f"/projects/{p}/uploads", "POST", content=drawing()).json()
    body = dict(source_id=src["id"], keep_edits_from=w.v, config=OBJECTS)
    w.call(f"/projects/{p}/versions", "POST", json=body, expected=404)
    w.user = owner


def test_controller_tests_stay_apart_from_exports(w, monkeypatch, tmp_path):
    body = dict(width_mm=60, size=256, controller="brother-pr1050x-j8")
    w.version(drawing(0))
    got = w.call(
        w.project + "/versions",
        "POST",
        json=dict(source_id=w.src["id"], config=body),
        expected=409,
    )
    assert got.json()["code"] == "EXPERIMENTAL_DISABLED"

    monkeypatch.setenv("STITCHAI_EXPERIMENTAL", "true")
    lab = Workflow(tmp_path / "lab")
    lab.version(drawing(0), **{**OBJECTS, **body})
    one = Finished(lab, lab.v)
    report = lab.get(one.path + "/results")
    name = "experimental-brother-pr1050x-j8.zip"
    test = report["controller"]
    # The strict result stays what it was: no export.
    assert report["machine"] == "REJECTED"
    assert test["status"] == "EXPERIMENTAL", test
    assert one.files[name]["validation"] == "EXPERIMENTAL"
    assert "design.dst" not in one.files
    refused = one.read(name, expected=409)
    assert refused.json()["code"] == "EXPERIMENTAL_NOT_ACKNOWLEDGED"
    ident = one.files[name]["id"]
    raw = lab.call(
        f"/artifacts/{ident}/download?acknowledge=unverified-machine-test"
    ).content
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names = z.namelist()
        assert names[-1] == "EXPERIMENTAL-brother-pr1050x-j8.dst"
        assert "READ-FIRST.txt" in names and "thread_chart.json" in names


def test_a_changed_design_needs_approval_before_the_machine_file(w):
    im = Image.new("RGB", (240, 80), "white")
    ImageDraw.Draw(im).rectangle([20, 20, 220, 60], fill=(30, 45, 105))
    out = io.BytesIO()
    im.save(out, "PNG")
    w.version(out.getvalue(), **{**OBJECTS, "width_mm": 40})
    one = Finished(w, w.v)
    assert one.job["machine"] == "EXPORTED"
    # As read from the artwork, the strict file needs no further decision.
    assert w.get(one.path + "/approval")["required"] is False
    one.read("design.dst")
    graph = ObjectGraph.from_dict(one.json("object_graph.json"))
    edit = dict(op="set_spacing", object=graph.active[0].id, spacing_mm=0.45)
    child = w.post(one.path + "/objects", edits=[edit], expected=one.native)
    two = Finished(w, child["id"])
    assert two.job["machine"] == "EXPORTED"
    refused = two.read("design.dst", expected=409)
    assert refused.json()["code"] == "APPROVAL_REQUIRED"
    path = two.path + "/approval"
    w.post(path, approved=True, expected=two.native)
    two.read("design.dst")
    w.post(path, approved=False, expected=two.native)
    two.read("design.dst", expected=409)
    # An approval of one version says nothing about the next one.
    w.post(path, approved=True, expected=two.native)
    edit = dict(edit, spacing_mm=0.5)
    child = w.post(two.path + "/objects", edits=[edit], expected=two.native)
    Finished(w, child["id"]).read("design.dst", expected=409)


def test_a_person_decides_every_disputed_place(w):
    w.version(pale(), **OBJECTS)
    one = Finished(w, w.v)
    review = one.json("review.json")
    # The page needs these to draw the places over the picture.
    assert review["picture"]["size_px"] == [480, 280]
    rows = {p["id"]: p for p in review["places"]}
    assert rows and all(p["decision"] is None for p in rows.values())
    key = max(rows, key=lambda k: rows[k]["area_mm2"])
    assert rows[key]["kind"] == "faint" and rows[key]["outline"]
    path = one.path + "/places"
    for body, code in (
        (dict(answers={}, expected=one.native), 422),
        (dict(answers={key: "both"}, expected=one.native), 422),
        (dict(answers={"../x": "cloth"}, expected=one.native), 422),
        (dict(answers={"place-99": "cloth"}, expected=one.native), 404),
        (dict(answers={key: "cloth"}, expected="0" * 64), 409),
    ):
        w.call(path, "POST", json=body, expected=code)
    # Outlines and objects come from the published file, not from the browser.
    after = {}
    for answer in ("artwork", "cloth"):
        child = w.post(path, answers={key: answer}, expected=one.native)
        assert child["change"]["answers"] == {key: answer}
        edit = child["config"]["object_revisions"][0]["edits"][0]
        assert edit["op"] == "decide_region" and edit["decision"] == answer
        assert edit["outline"] == rows[key]["outline"]
        assert edit["objects"] == (rows[key]["objects"] if answer == "cloth" else [])
        done = Finished(w, child["id"])
        assert w.get(done.path + "/approval")["required"] is True
        after[answer] = ObjectGraph.from_dict(done.json("object_graph.json"))
        # Nothing is left to decide. A left-out petal is no part of the design any more.
        left = [p for p in done.json("review.json")["places"] if p["area_mm2"] > 50]
        assert {p["decision"] for p in left} <= {answer}
        assert bool(left) == (answer == "artwork")
    assert len(after["cloth"].active) < len(after["artwork"].active)
    assert one.json("review.json") == review


def test_review_names_sizes_marks_and_ways(w):
    one = Finished(w, hoop_width=100, hoop_height=100)
    review = one.json("review.json")
    sizes = {r["width_mm"]: r for r in review["sizes"]["sizes"]}
    # The converted size has a row of its own.
    assert set(sizes) == {50, 60, 75, 100, 125, 150, 200}
    assert sizes[100]["fits_selected_hoop"] and not sizes[125]["fits_selected_hoop"]
    assert (review["sizes"]["advised_width_mm"] or 0) <= 100
    assert sum(v["marks"] for v in review["marks"].values()) >= 2
    path = one.path + "/candidates"
    made = w.post(path, mode="production", expected=one.native)
    assert made["change"]["kind"] == "production" and made["change"]["title"]
    # Everything it changes was offered, and it is not complete without a yes.
    done = Finished(w, made["id"])
    assert w.get(done.path + "/approval")["required"] is True
    assert done.json("review.json")["changes"]


def test_more_thread_stops_are_searched_and_only_offered(w):
    """Two far parts of one thread: a jump count of five can't carry the move."""
    im = Image.new("RGB", (900, 200), "white")
    pen = ImageDraw.Draw(im)
    pen.rectangle([20, 60, 120, 140], fill=(190, 25, 49))
    pen.rectangle([400, 60, 500, 140], fill=(30, 45, 105))
    pen.rectangle([780, 60, 880, 140], fill=(190, 25, 49))
    out = io.BytesIO()
    im.save(out, "PNG")
    w.version(out.getvalue(), **{**OBJECTS, "width_mm": 105, "hoop_width": 200})
    one = Finished(w, w.v)
    assert one.job["quality"] == "SUPPORTED"

    def row(job):
        rows = w.get(job.path + "/results")["machines"]
        return next(m for m in rows if m["profile"] == "brother-pr1050x-j5")

    assert row(one)["status"] == "NOT_POSSIBLE" and row(one)["more_visits"]
    path = one.path + "/candidates"
    w.call(
        path,
        "POST",
        json=dict(mode="visits", profile="melco-j4", expected=one.native),
        expected=422,
    )
    look = w.post(path, mode="visits", expected=one.native)
    assert look["config"]["visits"] == "brother-pr1050x-j5"
    two = Finished(w, look["id"])
    # The search itself changes no stitch.
    assert two.native == one.native
    offer = [
        p for p in two.json("review.json")["proposals"] if p["key"] == "extra_visits"
    ]
    assert len(offer) == 1 and offer[0]["separate"]
    assert offer[0]["details"][0]["added_stops"] >= 1
    yes = w.post(
        two.path + "/proposals/extra_visits", accepted=True, expected=two.native
    )
    assert "visits" not in yes["config"]
    three = Finished(w, yes["id"])
    assert three.job["quality"] == "SUPPORTED"
    assert row(three)["status"] == "TEST_ONLY"
    # What the Studio says is what the export does.
    field = Profile(width=200, height=100)
    for job, works in ((one, False), (three, True)):
        document = parse(job.read("design.stai").content)
        if works:
            assert compile_controller(document, "brother-pr1050x-j5", field)
        else:
            with pytest.raises(ValueError, match="long (jump|travel)"):
                compile_controller(document, "brother-pr1050x-j5", field)


def test_a_drawn_correction_sews_new_stitches(w):
    one = Finished(w)
    graph = ObjectGraph.from_dict(one.json("object_graph.json"))
    look = one.json("review.json")["look"]
    assert look["measured"] and one.read("look.png").content[:4] == b"\x89PNG"
    path = one.path + "/objects"
    opening = [[-12, -3], [-8, -3], [-8, 1], [-12, 1]]
    new = "ink-" + str(1 + max(int(c.split("-")[1]) for c in graph.colors))
    edits = [
        dict(op="protect_opening", outline=opening),
        dict(op="add_thread", color=new, rgb=[20, 120, 60]),
        dict(op="add_area", outline=[[15, 9], [24, 9], [24, 14], [15, 14]], color=new),
    ]
    child = w.post(path, edits=edits, expected=one.native)
    done = Finished(w, child["id"])
    after = ObjectGraph.from_dict(done.json("object_graph.json"))
    assert after.colors[new] == [20, 120, 60] and after.metrics["protected"]
    assert done.native != one.native
    # The opening holds no stitch, the new area holds some.
    scene = parse(done.read("design.stai").content)
    points = [tuple(c["point"]) for c in scene["commands"] if c["op"] == "STITCH"]
    assert not [p for p in points if -11.5 < p[0] < -8.5 and -2.5 < p[1] < 0.5]
    assert len([p for p in points if 15 < p[0] < 24 and 9 < p[1] < 14]) > 30
    # The first version stays as it was, and a changed design waits for its owner.
    assert w.get(one.path)["state"] == "SUCCEEDED"
    assert w.get(done.path + "/approval")["required"] is True
    # A refused correction says why, in words.
    bad = [dict(op="protect_opening", outline=[[28, 0], [28.1, 0], [28, 0.1]])]
    said = w.call(path, "POST", json=dict(edits=bad, expected=one.native), expected=422)
    assert said.json()["code"] == "INVALID_OBJECT_EDIT" and said.json()["detail"]


def test_shades_can_be_kept_apart_in_a_new_version(w):
    one = Finished(w)
    path = one.path + "/candidates"
    body = dict(mode="shades", expected=one.native)
    close = w.post(path, **body)
    assert (
        close["config"]["shades"] == "close"
        and "shades" not in w.get("/versions/" + one.job["version_id"])["config"]
    )
    assert close["change"]["kind"] == "shades"
    done = Finished(w, close["id"])
    # This drawing has no shades, so nothing new is found and nothing is lost.
    assert len(done.json("object_graph.json")["colors"]) == 3
    # It is offered once, and edits of one reading never reach the other.
    again = dict(body, expected=done.native)
    w.call(done.path + "/candidates", "POST", json=again, expected=404)
    edits = dict(source_id=w.src["id"], keep_edits_from=close["id"], config=OBJECTS)
    w.call(w.project + "/versions", "POST", json=edits, expected=409)


def test_kept_readings_stay_in_their_workspace(w, tmp_path):
    w.s = w.s.model_copy(update=dict(readings=tmp_path / "readings"))

    def result(f):
        return w.get(f.path + "/results")["diagnostics"]["reading"]

    first = Finished(w)
    graph = ObjectGraph.from_dict(first.json("object_graph.json"))
    key = next(o.id for o in graph.active if o.kind in ("fill", "column"))
    edits = [dict(op="set_spacing", object=key, spacing_mm=0.5)]
    child = w.post(first.path + "/objects", edits=edits, expected=first.native)["id"]
    second = Finished(w, child)
    assert (result(first), result(second)) == ("miss", "hit")
    # The kept reading leads to exactly the same stitches as a new one.
    w.s = w.s.model_copy(update=dict(readings=None))
    assert Finished(w, child).native == second.native != first.native
    # The same picture in another workspace is read again.
    w.s = w.s.model_copy(update=dict(readings=tmp_path / "readings"))
    folders = {p.name for p in (tmp_path / "readings").iterdir()}
    w.w = w.post("/workspaces", name="other")["id"]
    w.p = w.post("/projects", name="other", workspace_id=w.w)["id"]
    w.project = "/projects/" + w.p
    assert result(Finished(w)) == "miss"
    assert len({p.name for p in (tmp_path / "readings").iterdir()} - folders) == 1
