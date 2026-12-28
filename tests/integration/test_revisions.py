import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from tracevouch_sdk import TraceVouchClient

from src.api.main import app
from src.tracevouch import editor, storage


def fixture(name="Review"):
    return editor.Scenario(
        name=name,
        steps=[
            {
                "id": "step",
                "agent_name": "Writer",
                "action": "review",
                "observation": {"verdict": "pass", "password": "private"},
                "expected_verdict": "pass",
            }
        ],
    )


def test_sdk_history(monkeypatch):
    sdk = TraceVouchClient()
    with TestClient(app) as server:

        def request(method, url, **kwargs):
            return server.request(
                method,
                url,
                headers=kwargs["headers"],
                json=kwargs.get("json"),
                params=kwargs.get("params"),
            )

        monkeypatch.setattr("tracevouch_sdk.client.httpx.request", request)
        item = sdk.create_scenario("Review", "", [fixture().steps[0].model_dump()])
        key = item["id"]
        old = sdk.get_scenario_revision(key, 1)
        assert "private" not in str(old)
        assert old["scenario"] == item
        sdk.update_scenario(key, item)
        assert len(sdk.list_scenario_revisions(key)) == 1
        item["steps"][0]["observation"] = "fail"
        sdk.update_scenario(key, item)
        assert sdk.run_scenario(key)["revision"] == 2
        assert sdk.run_scenario(key)["verdict"] == "fail"
        report = sdk.run_scenario_revision(key, 1)
        assert report["sha256"] == old["sha256"]
        assert report["matched"]
        assert sdk.get_scenario(key) == item
        sdk.update_scenario(key, old["scenario"])
        assert [r["revision"] for r in sdk.list_scenario_revisions(key, 2, 1)] == [2, 1]
        assert sdk.run_scenario(key)["revision"] == 3
        assert sdk.get_scenario_revision(key, 3)["sha256"] == old["sha256"]
        assert sdk.get_scenario_revision(key, 1) == old
        assert (
            server.get(f"/scenarios/{key}/revisions/4", headers=sdk.headers).status_code
            == 404
        )
        assert server.get(f"/scenarios/{key}/revisions").status_code == 401
        sdk.delete_scenario(key)
        assert not editor.revisions(key)
        assert editor.run(key, 1) is None


def test_existing_database():
    item = fixture()
    item.steps[0].observation = "pass"
    with closing(sqlite3.connect(storage.DB)) as db, db:
        db.execute(
            "CREATE TABLE scenarios(id TEXT PRIMARY KEY,name_key TEXT UNIQUE NOT NULL,payload JSON NOT NULL)"
        )
        db.execute(
            "INSERT INTO scenarios VALUES(?,?,?)",
            (item.id, "review", item.model_dump_json()),
        )
    assert editor.run(item.id)["revision"] == 1
    item.name = "Changed"
    editor.save(item, create=False)
    assert editor.snapshot(item.id, 1)["scenario"].name == "Review"
    assert editor.snapshot(item.id)["revision"] == 2


def test_conflict_rolls_back():
    item = editor.save(fixture(), create=True)
    editor.save(fixture("Other"), create=True)
    item.name = "Other"
    with pytest.raises(sqlite3.IntegrityError):
        editor.save(item, create=False)
    assert editor.revisions(item.id) == [{"revision": 1, "name": "Review", "steps": 1}]


def test_workspace_history_isolation():
    item = editor.save(fixture(), create=True)
    item.description = "edited"
    editor.save(item, create=False)
    token = storage.owner.set("second")
    try:
        assert editor.snapshot(item.id, 1) is None
        assert not editor.revisions(item.id)
    finally:
        storage.owner.reset(token)


def test_recreated_scenario_rejects_stale_writes():
    old = editor.save(fixture(), create=True)
    assert editor.remove(old.id, 1)
    replacement = editor.save(old, create=True)
    assert replacement.id != old.id
    assert not editor.remove(old.id, 1)
    assert editor.save(old, create=False, expected_revision=1) is None
    assert editor.get(replacement.id) == replacement
