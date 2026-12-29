import gzip
import json
import secrets

import pytest
from fastapi.testclient import TestClient
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
    ExportTraceServiceRequest,
)
from tracevouch_sdk import TraceVouchClient

from src.api.main import app

TRACE = "ab" * 16
ROOT = "01" * 8
CHILD = "02" * 8
HEADERS = {"X-API-KEY": "dev-secret-token"}


def signin(c, name):
    result = c.post(
        "/auth/register",
        headers=HEADERS,
        json={"email": name + "@example.com", "password": secrets.token_urlsafe(18)},
    )
    token = result.json()["access_token"]
    c.headers.update({**HEADERS, "Authorization": "Bearer " + token})


@pytest.fixture
def client():
    with TestClient(app) as c:
        signin(c, "local")
        yield c


def span(sid=ROOT, parent=None, **attrs):
    return {
        "traceId": TRACE,
        "spanId": sid,
        "parentSpanId": parent or "",
        "name": "worker",
        "startTimeUnixNano": "1700000000000000000",
        "endTimeUnixNano": "1700000000005000000",
        "attributes": [
            {
                "key": k,
                "value": {"intValue": str(v)} if type(v) is int else {"stringValue": v},
            }
            for k, v in attrs.items()
        ],
    }


def batch(*spans):
    return {"resourceSpans": [{"scopeSpans": [{"spans": list(spans)}]}]}


def test_reordered_agent_tool_usage_and_retries(client):
    child = span(
        CHILD,
        ROOT,
        **{
            "gen_ai.tool.name": "send_email",
            "gen_ai.input.messages": "private prompt",
            "gen_ai.usage.input_tokens": 2000,
            "gen_ai.usage.output_tokens": 1000,
            "gen_ai.request.model": "demo",
            "tracevouch.input_per_million": 2,
            "tracevouch.output_per_million": 6,
        },
    )
    child["status"] = {"code": 2, "message": "private error"}
    child["events"] = [{"name": "private event"}]
    path = "/traces/" + TRACE
    response = client.post("/v1/traces", json=batch(child))
    assert response.status_code == 200 and response.json() == {}
    trace = client.get(path).json()
    assert trace["metadata"]["spans"][0]["missing_parent_id"] == ROOT
    assert trace["steps"][0]["error"]
    assert "private" not in json.dumps(trace)
    absence = [{"path": "steps.0.observation.approval", "op": "missing"}]
    partial = client.post(path + "/assert", json=absence).json()
    assert partial["verdict"] == "unknown"
    assert partial["evidence"][0]["reason"] == "incomplete_execution"
    rules = [{"path": "steps.0.action", "op": "eq", "value": "save_draft"}]
    assert client.post(path + "/assert", json=rules).json()["verdict"] == "fail"
    assert client.post("/v1/traces", json=batch(child)).status_code == 200
    assert client.get(path).json()["result"]["verdict"] == "fail"
    parent = span(**{"gen_ai.agent.name": "Coordinator"})
    assert client.post("/v1/traces", json=batch(parent)).status_code == 200
    trace = client.get(path).json()
    assert trace["result"] is None
    assert client.post(path + "/assert", json=absence).json()["verdict"] == "pass"
    root, tool = trace["metadata"]["spans"]
    assert root["span_id"] == tool["parent_span_id"] == ROOT
    assert tool["duration_ms"] == 5
    assert trace["steps"][0]["agent_name"] == "Coordinator"
    usage = client.get("/usage").json()
    assert usage["total"]["calls"] == 1 and usage["total"]["estimated_usd"] == 0.01
    assert usage["agents"][0]["name"] == "Coordinator"
    signin(client, "other")
    assert client.get(path).status_code == 404
    assert client.get("/usage").json()["total"]["calls"] == 0


def test_binary_gzip(client):
    export = ExportTraceServiceRequest()
    group = export.resource_spans.add().scope_spans.add()
    for i in (1, 2):
        group.spans.add(
            trace_id=bytes([i]) * 16,
            span_id=bytes.fromhex(ROOT),
            name="read",
            start_time_unix_nano=1,
            end_time_unix_nano=2,
        )
    response = client.post(
        "/v1/traces",
        content=gzip.compress(export.SerializeToString()),
        headers={"Content-Type": "application/x-protobuf", "Content-Encoding": "gzip"},
    )
    assert response.status_code == 200 and response.content == b""
    assert response.headers["content-type"] == "application/x-protobuf"
    assert len(client.get("/traces").json()) == 2


def test_auth():
    with TestClient(app) as c:
        for headers in ({}, HEADERS):
            assert c.post("/v1/traces", json={}, headers=headers).status_code == 401
    with pytest.raises(RuntimeError):
        TraceVouchClient().otlp_http_options()


def test_invalid_batches_are_atomic(client):
    valid = {**span(), "traceId": "ef" * 16}
    for invalid in (
        span("00" * 8),
        span(ROOT, ROOT),
        span("123"),
        {**span(), "endTimeUnixNano": "2"},
    ):
        assert client.post("/v1/traces", json=batch(valid, invalid)).status_code == 400
    assert client.get("/traces").json() == []
    assert client.post("/v1/traces", json=batch(span())).status_code == 200
    assert (
        client.post(
            "/v1/traces", json=batch({**span(), "name": "overwrite"})
        ).status_code
        == 400
    )
    assert client.get("/traces/" + TRACE).json()["name"] == "worker"


def test_malformed_and_oversized(client):
    path = "/v1/traces"
    binary = {"Content-Type": "application/x-protobuf"}
    assert client.post(path, content=b"bad", headers=binary).status_code == 400
    assert client.post("/traces", content=b"bad", headers=binary).status_code == 415
    assert (
        client.post(
            path, content=b"bad", headers={**binary, "Content-Encoding": "gzip"}
        ).status_code
        == 400
    )
    assert (
        client.post(
            path,
            content=gzip.compress(bytes(1048577)),
            headers={**binary, "Content-Encoding": "gzip"},
        ).status_code
        == 413
    )
    assert client.post(path, json={"resourceSpans": None}).status_code == 400
    assert client.post(path, json={}).status_code == 200


def test_late_span_cannot_save_stale_verdict(client, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from src.api import main

    path = "/traces/" + TRACE
    root = span(**{"gen_ai.agent.name": "Planner"})
    child = span(CHILD, ROOT, **{"gen_ai.tool.name": "send_email"})
    assert client.post("/v1/traces", json=batch(root)).status_code == 200
    original = client.get(path + "?with_revision=true").json()
    rules = [
        {"path": "steps.0.action", "op": "eq", "value": original["steps"][0]["action"]}
    ]
    started, resume = Event(), Event()
    evaluate = main.evaluate

    def pause(trace, rules):
        result = evaluate(trace, rules)
        assert result["verdict"] == "pass"
        started.set()
        assert resume.wait(10)
        return result

    with monkeypatch.context() as patch, ThreadPoolExecutor(max_workers=1) as pool:
        patch.setattr(main, "evaluate", pause)
        pending = pool.submit(client.post, path + "/assert", json=rules)
        try:
            assert started.wait(10)
            assert client.post("/v1/traces", json=batch(child)).status_code == 200
        finally:
            resume.set()
        response = pending.result(timeout=10)
    current = client.get(path).json()
    assert original["steps"] != current["steps"]
    assert current["result"] is None, current["result"]
    assert response.status_code == 409
    assert client.post(path + "/assert", json=rules).json()["verdict"] == "fail"
    stale = {"rules": rules, "trace_revision": original["trace_revision"]}
    assert client.post(path + "/assert", json=stale).status_code == 409
    latest = client.get(path + "?with_revision=true").json()
    assert latest["result"]["verdict"] == "fail"
    assert latest["trace_revision"] != original["trace_revision"]
    assert client.post("/v1/traces", json=batch(child)).status_code == 200
    assert client.get("/traces/my?with_revision=true").json()["items"] == [latest]


@pytest.mark.parametrize(
    "route",
    [
        "/traces",
        "/traces/my",
        "/traces/" + TRACE,
        "/traces/" + TRACE + "/visualize?include_trace=true",
    ],
)
def test_trace_read_keeps_verdict_from_same_snapshot(client, monkeypatch, route):
    import sqlite3
    from concurrent.futures import ThreadPoolExecutor
    from contextlib import closing
    from threading import Event

    from src.tracevouch import storage

    path = "/traces/" + TRACE
    root = span(**{"gen_ai.agent.name": "Planner"})
    child = span(CHILD, ROOT, **{"gen_ai.tool.name": "send_email"})
    assert client.post("/v1/traces", json=batch(root)).status_code == 200
    rules = [{"path": "steps.0.action", "op": "eq", "value": "Planner"}]
    assert client.post(path + "/assert", json=rules).json()["verdict"] == "pass"
    original = client.get(path).json()
    # Allow a writer to commit between the reader's step and result queries.
    for db in storage.DB.parent.glob("test-*.db"):
        with closing(sqlite3.connect(db)) as conn:
            assert conn.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
    started, resume = Event(), Event()
    scored = storage._scored

    def pause(*args):
        started.set()
        assert resume.wait(10)
        return scored(*args)

    with monkeypatch.context() as patch, ThreadPoolExecutor(max_workers=1) as pool:
        patch.setattr(storage, "_scored", pause)
        pending = pool.submit(client.get, route)
        try:
            assert started.wait(10)
            assert client.post("/v1/traces", json=batch(child)).status_code == 200
        finally:
            resume.set()
        data = pending.result(timeout=10).json()
    if route == "/traces":
        assert data == [original]
    elif route == "/traces/my":
        assert data["items"] == [original]
    elif route == path:
        assert data == original
    else:
        assert data["trace"] == original
    current = client.get(path).json()
    assert current["result"] is None
    assert current["steps"] != original["steps"]


def compare_exports(client, left, right):
    candidate = "cd" * 16
    for s in right:
        s["traceId"] = candidate
    for group in [left, right]:
        assert client.post("/v1/traces", json=batch(*group)).status_code == 200
    return client.get(f"/traces/{TRACE}/compare/{candidate}").json()["comparison"]


def tree(prefix, agent="Planner", operations=("draft", "draft"), tied=False):
    root = prefix * 8
    result = [span(root, **{"gen_ai.agent.name": agent})]
    for i, operation in enumerate(operations):
        child = span(
            prefix * 7 + f"{i + 10:02x}", root, **{"gen_ai.tool.name": operation}
        )
        if not tied:
            child["startTimeUnixNano"] = str(
                int(child["startTimeUnixNano"]) + i * 1000000
            )
        result.append(child)
    return result


def test_otlp_independent_runs_match_by_occurrence(client):
    a, b = tree("01"), tree("02")
    b[1]["endTimeUnixNano"] = "1700000000008000000"
    result = compare_exports(client, a, b)
    assert result["verdict"] == "pass"
    assert not result["added"] and not result["removed"]
    assert [(row["baseline_id"], row["candidate_id"]) for row in result["steps"]] == [
        (x["spanId"], y["spanId"]) for x, y in zip(a[1:], b[1:])
    ]


@pytest.mark.parametrize(
    "options",
    [
        {"agent": "Writer"},
        {"operations": ("send", "draft")},
        {"operations": ("draft",)},
        {"operations": ("draft", "draft", "draft")},
    ],
)
def test_otlp_structural_changes_fail(client, options):
    assert (
        compare_exports(client, tree("01"), tree("02", **options))["verdict"] == "fail"
    )


def test_otlp_ambiguous_occurrence_unknown(client):
    result = compare_exports(client, tree("01", tied=True), tree("02", tied=True))
    assert result["verdict"] == "unknown"
    assert "ambiguous_alignment" in result["reasons"]


def test_otlp_reordered_tools_fail(client):
    result = compare_exports(
        client,
        tree("01", operations=("read", "write")),
        tree("02", operations=("write", "read")),
    )
    assert result["verdict"] == "fail"
    assert any(change.get("field") == "order" for change in result["changed"])


def test_otlp_parent_change_with_same_tool_agent(client):
    a, b = tree("01"), tree("02", agent="Different")
    for child in a[1:] + b[1:]:
        child["attributes"].append(
            {"key": "gen_ai.agent.name", "value": {"stringValue": "Fixed"}}
        )
    result = compare_exports(client, a, b)
    assert result["verdict"] == "fail"
    assert len(result["added"]) == len(result["removed"]) == 2


def test_otlp_unavailable_parent_cannot_pass(client):
    result = compare_exports(client, tree("01")[1:], tree("02")[1:])
    assert result["verdict"] == "unknown"
    assert "incomplete_execution" in result["reasons"]
    assert not result["added"] and not result["removed"]


def test_simultaneous_distinct_tools_ignore_random_id_order(client):
    a = tree("01", operations=("draft", "read"), tied=True)
    b = tree("02", operations=("read", "draft"), tied=True)
    result = compare_exports(client, a, b)
    assert result["verdict"] == "pass"
    assert not result["changed"]


@pytest.mark.parametrize("side", ["input", "output"])
def test_partial_otlp_counts_once(client, side):
    event = span(
        **{"gen_ai.request.model": "partial-model", f"gen_ai.usage.{side}_tokens": 17}
    )
    for _ in range(2):
        assert client.post("/v1/traces", json=batch(event)).status_code == 200
    report = client.get("/usage").json()
    assert report["total"][side + "_tokens"] == 17
    assert report["total"]["partial"] == report["agents"][0]["partial"] == 1
    assert report["models"][0]["name"] == "partial-model"


def test_model_with_agent_and_no_counts_is_partial(client):
    event = span(**{"gen_ai.agent.name": "Writer", "gen_ai.request.model": "demo"})
    assert client.post("/v1/traces", json=batch(event)).status_code == 200
    report = client.put(
        "/usage/budget", json={"agent": "Writer", "monthly_usd": 1}
    ).json()
    assert report["agents"][0]["status"] == "incomplete"
    assert report["models"][0]["name"] == "demo"
    assert report["total"]["partial"] == 1


def test_legacy_retry_enriches_once_and_conflicts_still_fail(client):
    from unittest.mock import patch

    from src.tracevouch import otlp

    event = span(**{"gen_ai.usage.input_tokens": 7})
    original = otlp._event

    def legacy(*args):
        result = original(*args)
        result.pop("partial_call")
        return result

    with patch.object(otlp, "_event", legacy):
        assert client.post("/v1/traces", json=batch(event)).status_code == 200
    for _ in range(2):
        assert client.post("/v1/traces", json=batch(event)).status_code == 200
    total = client.get("/usage").json()["total"]
    assert total["input_tokens"] == 7 and total["calls"] == 1
    conflict = span(**{"gen_ai.usage.input_tokens": 8})
    assert client.post("/v1/traces", json=batch(conflict)).status_code == 400


def test_compare_uses_one_snapshot(client, monkeypatch):
    import sqlite3
    from contextlib import closing

    from src.tracevouch import storage

    root = span(**{"gen_ai.agent.name": "Planner"})
    child = span(CHILD, ROOT, **{"gen_ai.tool.name": "send"})
    baseline = "cd" * 16
    assert (
        client.post(
            "/v1/traces", json=batch(root, {**root, "traceId": baseline})
        ).status_code
        == 200
    )
    for db in storage.DB.parent.glob("test-*.db"):
        with closing(sqlite3.connect(db)) as conn:
            assert conn.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
    read = storage.read
    updated = False

    def between(c, row):
        nonlocal updated
        trace = read(c, row)
        if not updated:
            updated = True
            assert client.post("/v1/traces", json=batch(child)).status_code == 200
        return trace

    monkeypatch.setattr(storage, "read", between)
    assert client.get(f"/traces/{TRACE}/compare/{TRACE}").status_code == 422
    report = client.get(f"/traces/{baseline}/compare/{TRACE}").json()
    assert updated and report["comparison"]["verdict"] == "pass"
    assert report["baseline"]["id"] != report["candidate"]["id"]
    assert report["candidate"]["steps"][0]["action"] == "Planner"
    assert client.get("/traces/" + TRACE).json()["steps"][0]["action"] == "send"


@pytest.mark.parametrize(
    "target",
    [
        {"step_id": ROOT, "path": "action"},
        {"path": "steps[0].action"},
        {"path": "steps.0.action"},
    ],
)
def test_timeline_resolves_rule_targets(client, target):
    assert client.post("/v1/traces", json=batch(span())).status_code == 200
    path = "/traces/" + TRACE
    rule = {**target, "op": "eq", "value": "different"}
    assert client.post(path + "/assert", json=[rule]).json()["verdict"] == "fail"
    assert client.get(path + "/visualize").json()["positions"][0]["verdict"] == "fail"
