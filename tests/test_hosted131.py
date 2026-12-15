"""Relational prototype exercised only against isolated in-memory data."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1] / "infrastructure"


def test_scope_and_lineage():
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE projects(id UUID PRIMARY KEY,workspace_id UUID,deleted TIMESTAMP);
        CREATE TABLE profiles(id UUID PRIMARY KEY);
        CREATE TABLE members(workspace_id UUID,user_id UUID);
        CREATE TABLE versions(id UUID PRIMARY KEY,project_id UUID);
        INSERT INTO projects VALUES(1,1,NULL),(2,2,NULL);
        INSERT INTO profiles VALUES(1),(2);
        INSERT INTO members VALUES(1,1),(2,2);
        INSERT INTO versions VALUES(1,1),(2,2);
        """)
        db.executescript((ROOT / "creative131.sql").read_text())
        query = (ROOT / "creative131_read.sql").read_text()
        db.executescript("""
        INSERT INTO creative_briefs VALUES(1,'{}'),(2,'{}');
        INSERT INTO creative_requests VALUES(1,42,'{}','completed',CURRENT_TIMESTAMP);
        """)
        insert = "INSERT INTO creative_revisions VALUES(?,4,NULL,42,'private-key',?,'{}',CURRENT_TIMESTAMP)"
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(insert, (2, "a" * 64))
        db.execute(insert, (1, "a" * 64))
        approve = "INSERT INTO creative_approvals VALUES(1,5,4,?,1,CURRENT_TIMESTAMP)"
        with pytest.raises(sqlite3.IntegrityError):
            db.execute(approve, ("b" * 64,))
        db.execute(approve, ("a" * 64,))
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO creative_conversions VALUES(1,5,2)")
        db.execute("INSERT INTO creative_conversions VALUES(1,5,1)")
        params = dict(profile=1, project=1, revision=4)
        assert db.execute(query, params).fetchone()[3:] == (42, "completed", 1)
        assert db.execute(query, params | dict(profile=2)).fetchone() is None
        db.execute("DELETE FROM members")
        assert db.execute(query, params).fetchone() is None
