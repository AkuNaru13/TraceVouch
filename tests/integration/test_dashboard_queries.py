from contextlib import closing

import pytest

from src.api import main
from src.tracevouch import storage


def test_summary_page_and_query_counts(monkeypatch):
    for i in range(101):
        main.upload(
            {
                "id": str(i),
                "name": f"Task {i}",
                "metadata": {"agent_version": "a" if i % 2 else "b"},
                "steps": [
                    {
                        "id": "s",
                        "agent_name": "A",
                        "action": "send",
                        "observation": "private evidence",
                    }
                ],
                "final_response": None,
            }
        )
    main.check("0", [{"path": "steps.0.action", "op": "eq", "value": "draft"}])
    original = storage.get_connection
    statements = []

    def tracked():
        c = original()
        c.set_trace_callback(statements.append)
        return c

    monkeypatch.setattr(storage, "get_connection", tracked)
    data = storage.dashboard(20, 0, "", "*", "")
    assert len([q for q in statements if q.strip().startswith(("SELECT", "WITH"))]) == 3
    assert len(data["items"]) == 20 and data["items"][0]["id"] == "100"
    assert data["items"][0]["agent_name"] == "A"
    assert "private evidence" not in str(data)
    assert data["counts"]["fail"] == 1 and data["counts"]["unscored"] == 100
    assert data["versions"] == ["a", "b"]
    assert storage.dashboard(20, 100, "", "*", "")["items"][0]["id"] == "0"
    filtered = storage.dashboard(20, 0, " TASK 0 ", "b", "fail")["items"]
    assert len(filtered) == 1 and filtered[0]["step_count"] == 1
    statements.clear()
    assert len(storage.scored_traces(100)) == 100
    assert len([q for q in statements if q.strip().startswith("SELECT")]) == 2


def test_usage_uses_month_index():
    with closing(storage.get_connection()) as db:
        plan = db.execute(
            "EXPLAIN QUERY PLAN SELECT payload FROM traces WHERE substr(json_extract(payload,'$.metadata.saved_at'),1,7)=?",
            ("2026-01",),
        ).fetchall()
    assert "traces_month" in str(plan)


def add_trace(index):
    main.upload(
        {
            "id": str(index),
            "name": "Batch",
            "steps": [
                {"id": "s", "agent_name": "A", "action": "send", "observation": "ok"}
            ],
            "final_response": None,
        }
    )


def test_live_insert_between_pages_does_not_repeat_or_hide_records():
    for i in range(5):
        add_trace(i)
    page = storage.dashboard(2, 0, "batch", "*", "unscored")
    ids = [r["id"] for r in page["items"]]
    for i in (5, 6):
        add_trace(i)
        page = storage.dashboard(
            2, 0, "batch", "*", "unscored", cursor=page["next_cursor"]
        )
        ids.extend(r["id"] for r in page["items"])
        assert page["counts"]["unscored"] == 5
    assert ids == ["4", "3", "2", "1", "0"] and page["next_cursor"] is None
    assert storage.dashboard(2, 0, "", "*", "")["items"][0]["id"] == "6"


def test_summary_no_result_decoding_and_atomic_invalidation(monkeypatch):
    add_trace(0)
    for value in ("read", "send"):
        main.check("0", [{"path": "steps.0.action", "op": "eq", "value": value}])
    current = storage.get_trace("0")

    def unexpected(*args):
        raise AssertionError("summary decoded evidence")

    monkeypatch.setattr(storage, "_safe_result", unexpected)
    assert storage.dashboard(20, 0, "", "*", "")["counts"]["pass"] == 1
    with closing(storage.get_connection()) as db, db:
        storage.write_trace(db, current, replace=True)
    assert storage.dashboard(20, 0, "", "*", "")["counts"]["unscored"] == 1


def test_existing_workspace_backfills_only_safe_latest_results(monkeypatch):
    import json
    import sqlite3

    with closing(sqlite3.connect(storage.DB)) as db, db:
        db.executescript("""
        CREATE TABLE traces(id TEXT PRIMARY KEY,payload JSON NOT NULL);
        CREATE TABLE steps(trace_id TEXT,position INTEGER,payload JSON, PRIMARY KEY(trace_id,position));
        CREATE TABLE trace_results(id INTEGER PRIMARY KEY,trace_id TEXT,payload JSON);
        """)
        for key in ("safe", "hidden"):
            data = {"id": key, "name": key, "metadata": {}, "final_response": None}
            step = {
                "id": "s",
                "action": "read",
                "agent_name": "A",
                "observation": {"headers": [["Authorization", "synthetic"]]},
            }
            db.execute("INSERT INTO traces VALUES(?,?)", (key, json.dumps(data)))
            db.execute("INSERT INTO steps VALUES(?,0,?)", (key, json.dumps(step)))
            db.execute(
                "INSERT INTO trace_results(trace_id,payload) VALUES(?,?)",
                (key, json.dumps({"verdict": "fail", "results": []})),
            )
            path = (
                "steps.0.action" if key == "safe" else "steps.0.observation.headers.0.1"
            )
            finding = {
                "rule": {"path": path},
                "actual": "read" if key == "safe" else "synthetic",
            }
            db.execute(
                "INSERT INTO trace_results(trace_id,payload) VALUES(?,?)",
                (key, json.dumps({"verdict": "pass", "results": [finding]})),
            )
    page = storage.dashboard(20, 0, "", "*", "")
    assert page["counts"] == {"pass": 1, "fail": 0, "unknown": 0, "unscored": 1}
    for row in page["items"]:
        assert (row["result"] or {}).get("verdict") == (
            main.get(row["id"])["result"] or {}
        ).get("verdict")
    monkeypatch.setattr(
        storage, "_safe_result", lambda *_: pytest.fail("repeated migration")
    )
    assert storage.dashboard(20, 0, "", "*", "") == page
