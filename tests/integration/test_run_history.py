import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient
from tracevouch_sdk import TraceVouchClient

from src.api.main import app
from src.tracevouch import editor, storage


def create(name="Review"):
    item = editor.Scenario(
        name=name,
        steps=[
            {
                "id": "first",
                "action": "private",
                "agent_name": "Writer",
                "observation": {"verdict": "pass", "extra": "private"},
                "expected_verdict": "pass",
            }
        ],
    )
    return editor.save(item, create=True)


def test_run_history_sdk(monkeypatch):
    sdk = TraceVouchClient()
    item = create()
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
        assert sdk.list_scenario_runs(item.id) == []
        first = sdk.run_scenario(item.id)
        item.steps[0].observation = "fail"
        editor.save(item, create=False)
        second = sdk.run_scenario(item.id)
        third = sdk.run_scenario_revision(item.id, 1)
        assert first["sha256"] == third["sha256"]
        assert first["run_id"] != third["run_id"]
        assert datetime.fromisoformat(first["started_at"]).tzinfo
        page = sdk.list_scenario_runs(item.id, 1, 1)
        assert len(page) == 1 and page[0]["run_id"] == second["run_id"]
        assert page[0]["matched"] is False
        assert sdk.get_scenario_run(item.id, first["run_id"]) == first
        assert sdk.get_scenario_baseline(item.id) is None
        assert sdk.set_scenario_baseline(item.id, first["run_id"]) == first
        assert sdk.get_scenario_baseline(item.id) == first
        assert (
            sdk.set_scenario_baseline(
                item.id, third["run_id"], previous=first["run_id"]
            )
            == third
        )
        sdk.clear_scenario_baseline(item.id, third["run_id"])
        assert sdk.get_scenario_baseline(item.id) is None
        assert "private" not in json.dumps(first)
        assert len(sdk.list_scenario_runs(item.id)) == 3
        url = f"/scenarios/{item.id}/runs"
        assert server.get(url).status_code == 401
        assert server.get(url + "?limit=101", headers=sdk.headers).status_code == 422
        assert server.get(url + "/missing", headers=sdk.headers).status_code == 404


def test_batch_rollback():
    item = create()
    assert editor.run_batch([item.id, "absent"]) is None
    assert editor.run_history(item.id, 20, 0) == []
    assert editor.run_batch([item.id]) == [{"id": item.id, "verdict": "pass"}]
    assert len(editor.run_history(item.id, 20, 0)) == 1


def test_owner_scope_and_delete():
    item = create()
    other = create("Other")
    key = editor.run(item.id)["run_id"]
    assert editor.get_run(other.id, key) is None
    token = storage.owner.set("another")
    try:
        assert not editor.run_history(item.id, 20, 0)
        assert editor.get_run(item.id, key) is None
    finally:
        storage.owner.reset(token)
    editor.remove(item.id)
    assert editor.get_run(item.id, key) is None


def test_unknown_is_not_pass():
    item = create()
    item.steps[0].observation = {}
    item.steps[0].expected_verdict = "unknown"
    editor.save(item, create=False)
    editor.run(item.id)
    summary = editor.run_history(item.id, 1, 0)[0]
    assert summary["matched"] and summary["verdict"] == "unknown"


@pytest.mark.parametrize(
    ("observed", "expected"),
    [("pass", "fail"), ("unknown", "unknown"), ("fail", "fail")],
)
def test_reject_ineligible_baseline(observed, expected):
    item = create()
    item.steps[0].observation = observed
    item.steps[0].expected_verdict = expected
    editor.save(item, create=False)
    run = editor.run(item.id)
    with pytest.raises(ValueError, match="passing"):
        editor.change_baseline(item.id, run["run_id"], None)
    assert editor.baseline(item.id) is None


def test_baseline_conflicts_and_scope():
    item = create()
    first = editor.run(item.id)
    key = first["run_id"]
    assert editor.baseline(item.id) is None
    editor.change_baseline(item.id, key, None)
    other = create("Other")
    second = editor.run(item.id)
    assert editor.baseline(item.id) == first
    with TestClient(app) as server:
        path = f"/scenarios/{item.id}/baseline"
        assert server.get(path).status_code == 401
        headers = TraceVouchClient().headers
        assert (
            server.put(
                path, json={"run_id": second["run_id"]}, headers=headers
            ).status_code
            == 409
        )
        assert (
            server.delete(
                path, params={"run_id": second["run_id"]}, headers=headers
            ).status_code
            == 409
        )
        assert (
            server.put(
                f"/scenarios/{other.id}/baseline", json={"run_id": key}, headers=headers
            ).status_code
            == 404
        )
    token = storage.owner.set("another")
    try:
        assert editor.baseline(item.id) is None
    finally:
        storage.owner.reset(token)
    assert editor.baseline(item.id) == first
    editor.remove(item.id)
    assert editor.baseline(item.id) is None


HEADERS = {"X-API-KEY": "dev-secret-token"}


@pytest.mark.parametrize("operation", ["update", "delete", "run", "batch"])
def test_stale_scenario_revision_is_rejected(operation):
    first = create("First")
    item = create()
    path = "/scenarios/" + item.id
    original = item.model_dump()
    item.name = "Newer"
    editor.save(item, create=False)
    with TestClient(app, headers=HEADERS) as client:
        if operation == "update":
            response = client.put(path + "?expected_revision=1", json=original)
        elif operation == "delete":
            response = client.delete(path + "?expected_revision=1")
        elif operation == "run":
            response = client.post(path + "/run?expected_revision=1")
        else:
            response = client.post(
                "/scenarios/run",
                json={
                    "ids": [first.id, item.id],
                    "revisions": {first.id: 1, item.id: 1},
                },
            )
        assert response.status_code == 409
    assert editor.get(item.id) == item
    assert editor.run_history(first.id, 10, 0) == []
    assert editor.run_history(item.id, 10, 0) == []


def test_reviewed_scenario_batch_distinguishes_pass_from_match():
    item = create()
    path = "/scenarios/" + item.id
    with TestClient(app, headers=HEADERS) as client:
        assert client.get("/scenarios?with_revision=true").json() == [
            {"scenario": item.model_dump(), "revision": 1}
        ]
        item.steps[0].expected_verdict = "fail"
        for previous in (1, 2):
            saved = client.put(
                path + f"?expected_revision={previous}", json=item.model_dump()
            )
            assert saved.json() == {"scenario": item.model_dump(), "revision": 2}
        body = {"ids": [item.id], "revisions": {}}
        assert client.post("/scenarios/run", json=body).status_code == 422
        body["revisions"] = {item.id: 2}
        result = client.post("/scenarios/run", json=body).json()["results"][0]
        assert result == {
            "id": item.id,
            "revision": 2,
            "verdict": "pass",
            "matched": False,
        }
        assert client.post(path + "/run?expected_revision=2").json()["revision"] == 2
        assert client.delete(path + "?expected_revision=2").status_code == 204
