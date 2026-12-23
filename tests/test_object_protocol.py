"""The evaluation rules match the code, and a freeze notices every change."""

import json

import pytest

from scripts import object_protocol as protocol


def test_written_limits_equal_the_limits_in_the_code():
    rules = json.loads(protocol.PROTOCOL.read_text(encoding="utf-8"))
    for key, value in protocol.limits().items():
        assert rules["supported_needs"][key] == value
    # No independent manifest is named before the owner decides.
    assert rules["sets"]["independent"]["manifests"] == []
    assert rules["settings"]["attempts_per_case"] == 1


def test_a_freeze_ends_with_any_change(tmp_path, monkeypatch):
    monkeypatch.setattr(
        protocol, "git", lambda *a: "" if a[0] == "status" else "c" * 40
    )
    record = tmp_path / "freeze.json"
    protocol.main("freeze", record)
    assert json.loads(record.read_text())["independent_run"] == "not authorized"
    protocol.main("check", record)
    with pytest.raises(FileExistsError):
        protocol.main("freeze", record)
    monkeypatch.setattr(protocol, "code_hash", lambda: "0" * 64)
    with pytest.raises(SystemExit, match="code_sha256"):
        protocol.main("check", record)


def test_uncommitted_work_cannot_be_frozen(tmp_path, monkeypatch):
    monkeypatch.setattr(protocol, "git", lambda *a: " M engine.py")
    with pytest.raises(SystemExit, match="commit"):
        protocol.main("freeze", tmp_path / "freeze.json")


def test_changed_limits_stop_the_freeze(monkeypatch):
    monkeypatch.setattr(protocol, "limits", lambda: dict(missing_share_at_most=0.5))
    with pytest.raises(SystemExit, match="disagree"):
        protocol.state()
