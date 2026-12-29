from contextlib import closing
from secrets import token_urlsafe
from sqlite3 import IntegrityError, connect
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from tracevouch_sdk import TraceVouchClient

from src.api import auth
from src.api.main import app
from src.tracevouch import auth as keys
from src.tracevouch import storage


@pytest.fixture
def client():
    with TestClient(app, headers={"X-API-KEY": keys.API_TOKEN}) as c:
        yield c


def register(c):
    credentials = {"email": "owner@example.com", "password": token_urlsafe(18)}
    r = c.post("/auth/register", json=credentials)
    assert r.status_code == 200
    c.headers["Authorization"] = "Bearer " + r.json()["access_token"]
    return credentials


def recording():
    return {
        "name": "Synthetic",
        "steps": [
            {
                "id": str(i),
                "agent_name": "Tester",
                "action": "read",
                "observation": "ok",
            }
            for i in (1, 2)
        ],
        "final_response": "ok",
    }


def test_fail_closed(monkeypatch, client):
    monkeypatch.delenv("API_TOKEN")
    assert keys.configured_token() is None
    monkeypatch.setenv("API_TOKEN", "x" * 31)
    monkeypatch.setattr(keys, "API_TOKEN", keys.configured_token())
    assert client.get("/traces").status_code == 503
    secret = token_urlsafe(32)
    monkeypatch.setenv("API_TOKEN", secret)
    monkeypatch.setattr(keys, "API_TOKEN", keys.configured_token())
    assert client.get("/traces").status_code == 401
    assert client.get("/traces", headers=TraceVouchClient().headers).status_code == 200


def test_bot_screen_and_minimal_failed_login_history(client):
    data = {"email": "fake@example.com", "password": token_urlsafe(18)}
    assert (
        client.post("/auth/register", json={**data, "website": "filled"}).status_code
        == 422
    )
    assert client.post("/auth/login", json=data).status_code == 401
    with closing(auth.accounts()) as db:
        assert db.execute("SELECT count(*) FROM users").fetchone()[0] == 0
        [(at, event)] = db.execute("SELECT * FROM security_events").fetchall()
        assert isinstance(at, int) and event == "login_failed"


def test_workload_limits_separate_account_and_ip(client):
    with closing(auth.workload_db()) as db, db:
        db.execute(
            "INSERT INTO attempts VALUES(?,?,?,?)",
            ("account:shared", "reads", int(auth.time.time()), 599),
        )
    assert client.get("/traces").status_code == 200
    assert client.get("/scenarios").status_code == 429
    register(client)
    assert client.get("/scenarios").status_code == 200
    with closing(auth.workload_db()) as db, db:
        db.execute("UPDATE attempts SET hits=1200 WHERE ip='testclient'")
    assert client.get("/traces").status_code == 429


def test_limits_and_opaque_ids(client):
    register(client)
    assert client.get("/dashboard/traces", params={"q": "x" * 513}).status_code == 422
    assert client.post("/scenarios/import", json=[{}] * 501).status_code == 422
    for path in ("/traces", "/scenarios"):
        assert client.get(path + "?limit=100").status_code == 200
        assert client.get(path + "?limit=101").status_code == 422
    assert (
        client.post("/traces", json={**recording(), "name": "x" * 257}).status_code
        == 422
    )
    key = client.post("/traces", json={**recording(), "name": "x" * 256}).json()["id"]
    assert UUID(key).version == 4
    path = f"/traces/{key}/assert"
    rule = {"path": "steps.0.action", "op": "eq", "value": "read"}
    assert client.post(path, json=[rule] * 32).status_code == 200
    assert client.post(path, json=[rule] * 33).status_code == 422
    assert client.post(path, json=[{**rule, "path": "x" * 1025}]).status_code == 422


def test_sdk_follows_capped_pages(monkeypatch):
    sdk = TraceVouchClient()

    def page(method, path, params):
        offset, size = params["offset"], params["limit"]
        assert 0 < size <= 100
        start = 205 - int(params["cursor"]) if params["cursor"] != "0" else offset
        assert not offset or params["cursor"] == "0"
        return {
            "items": list(range(205))[start : start + size],
            "next_cursor": str(205 - start - size) if start + size < 205 else None,
        }

    monkeypatch.setattr(sdk, "_request", page)
    assert sdk.list_traces() == list(range(205))
    assert sdk.list_scenarios(101, 3) == list(range(3, 104))


def test_step_evidence_and_erasure(client):
    credentials = register(client)
    uid = client.get("/auth/me").json()["id"]
    key = client.post("/traces", json=recording()).json()["id"]
    path = f"/traces/{key}"
    rules = [
        {"path": "steps.1.action", "op": "eq", "value": "other"},
        {"step_id": "2", "path": "action", "op": "eq", "value": "write"},
    ]
    assert client.post(path + "/assert", json=rules).status_code == 200
    scene = client.get(path + "/visualize?include_trace=true").json()
    assert [p["finding_indices"] for p in scene["positions"]] == [[], [0, 1]]
    rev = client.get(path + "?with_revision=true").json()["trace_revision"]
    assert client.delete(path + "?revision=stale").status_code == 409
    assert client.delete(path + "?revision=" + rev).status_code == 204
    assert client.get(path).status_code == 404
    assert client.post("/traces", json=recording()).status_code == 201
    scenario = {
        "name": "Sample",
        "steps": [{**recording()["steps"][0], "expected_verdict": "pass"}],
    }
    saved = client.post("/scenarios", json=scenario)
    assert saved.status_code == 201
    assert client.post("/scenarios/" + saved.json()["id"] + "/run").status_code == 200
    payload = {"confirm": "DELETE", "password": "wrong"}
    assert client.post("/auth/delete", json=payload).status_code == 403
    assert len(client.get("/traces").json()) == 1
    payload["password"] = credentials["password"]
    assert client.post("/auth/delete", json=payload).status_code == 204
    assert client.get("/auth/me").status_code == 401
    with closing(auth.accounts()) as db:
        assert not db.execute("SELECT id FROM users").fetchall()
        assert not db.execute("SELECT id FROM sessions").fetchall()
    with closing(connect(storage.workspace_path(uid))) as db:
        with pytest.raises(IntegrityError, match="Workspace retired"):
            db.execute("INSERT INTO traces VALUES('late','{}')")
        for table in (
            "steps",
            "traces",
            "trace_results",
            "trace_verdicts",
            "scenarios",
            "scenario_runs",
        ):
            assert db.execute("SELECT count(*) FROM " + table).fetchone()[0] == 0
