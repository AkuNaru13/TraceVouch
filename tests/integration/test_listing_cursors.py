from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from tracevouch_sdk import TraceVouchClient

from src.api import main
from src.tracevouch import editor, storage

STEP = {"id": "s", "action": "read", "agent_name": "QA", "observation": "ok"}


def add(kind, i):
    if kind == "traces":
        main.upload(
            {
                "id": str(i),
                "name": str(i),
                "steps": [{**STEP, "observation": i}],
                "final_response": "ok",
            }
        )
    else:
        editor.save(
            editor.Scenario(name=str(i), steps=[{**STEP, "expected_verdict": "pass"}]),
            create=True,
        )


@pytest.mark.parametrize("kind", ["traces", "scenarios"])
def test_sdk_live_pages(kind, monkeypatch):
    sdk = TraceVouchClient()
    client = TestClient(main.app, headers=sdk.headers)
    for i in range(101):
        add(kind, i)
    calls = []

    def request(method, url, **kwargs):
        params = kwargs["params"]
        response = client.get(url, params=params)
        calls.append(params)
        if len(calls) == 1:
            if kind == "traces":
                add(kind, 101)
            else:
                # Even removing the actual cursor row must not hide the oldest item.
                editor.remove(response.json()["items"][-1]["id"])
        return response

    monkeypatch.setattr("tracevouch_sdk.client.httpx.request", request)
    rows = sdk.list_traces() if kind == "traces" else sdk.list_scenarios()
    assert [int(r["name"]) for r in rows] == list(reversed(range(101)))
    assert len(calls) == 2 and calls[1]["offset"] == 0
    if kind == "traces":
        assert rows[-1]["steps"][0]["observation"] == 0


@pytest.mark.parametrize("kind", ["traces", "scenarios"])
def test_cursor_boundaries_and_reuse(kind):
    client = TestClient(main.app, headers=TraceVouchClient().headers)
    path = "/" + kind
    for i in range(4):
        add(kind, i)
    assert isinstance(client.get(path).json(), list)
    for query in (
        "cursor=-1",
        "cursor=invalid",
        "cursor=9223372036854775808",
        "cursor=2&offset=1",
    ):
        assert client.get(path + "?" + query).status_code == 422
    first = client.get(path + "?cursor=0&limit=1&offset=1").json()
    assert first["items"][0]["name"] == "2"
    assert first["has_more"]
    cursor = first["next_cursor"]
    with closing(storage.get_connection()) as db, db:
        if kind == "traces":
            db.execute("DELETE FROM traces")
        else:
            db.execute("DELETE FROM scenarios")
    add(kind, 5)
    assert client.get(path + "?cursor=" + cursor).json() == {
        "items": [],
        "has_more": False,
        "next_cursor": None,
    }


def test_personal_pages_and_revisions(monkeypatch):
    client = TestClient(main.app)

    def request(method, url, **kw):
        return client.request(
            method,
            url,
            headers=kw["headers"],
            params=kw.get("params"),
            json=kw.get("json"),
        )

    monkeypatch.setattr("tracevouch_sdk.client.httpx.request", request)
    sdk = TraceVouchClient()
    sdk.signup("pages@example.com", "Synthetic-pages")
    for i in range(2):
        sdk.create_scenario(str(i), "", [{**STEP, "expected_verdict": "pass"}])
        sdk.upload_trace(
            {"id": str(i), "name": str(i), "steps": [STEP], "final_response": "ok"}
        )
    for listing in (sdk.list_my_traces, sdk.list_my_scenarios):
        first = listing(limit=1)
        second = listing(limit=1, cursor=first["next_cursor"])
        assert second["items"][0]["name"] == "0"
        assert second["next_cursor"] is None
    response = client.get("/scenarios?cursor=0&with_revision=true", headers=sdk.headers)
    assert [r["revision"] for r in response.json()["items"]] == [1, 1]
