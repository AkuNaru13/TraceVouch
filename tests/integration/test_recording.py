import asyncio
import json

import pytest
from fastapi.testclient import TestClient
from tracevouch_sdk import TraceVouchClient

from src.api.main import app
from src.tracevouch.assertions import evaluate
from src.tracevouch.replay import compare_with_baseline


def test_wrong_tool_recording(monkeypatch):
    sdk = TraceVouchClient()
    with TestClient(app) as server:

        def request(method, url, **kwargs):
            return server.request(
                method, url, headers=kwargs["headers"], json=kwargs.get("json")
            )

        monkeypatch.setattr("tracevouch_sdk.client.httpx.request", request)

        @sdk.tool()
        def send_email(body):
            return body

        @sdk.record("Email assistant")
        def agent(prompt):
            return send_email(prompt)

        assert agent("private text") == "private text"
        trace = sdk.list_traces()[0]
        assert "private text" not in json.dumps(trace)
        assert trace["steps"][0]["action"] == "send_email"
        assert trace["steps"][0]["observation"]["duration_ms"] >= 0
        result = sdk.run_assertion(
            trace["id"], [{"path": "steps.0.action", "op": "eq", "value": "save_draft"}]
        )
        assert result["verdict"] == "fail"


@pytest.fixture
def recorder(monkeypatch):
    sdk = TraceVouchClient()
    traces = []
    monkeypatch.setattr(sdk, "upload_trace", traces.append)
    return sdk, traces


def test_errors_and_cleanup(recorder):
    sdk, traces = recorder

    @sdk.tool()
    def lookup():
        raise ValueError("private details")

    @sdk.record()
    def agent():
        lookup()

    with pytest.raises(ValueError, match="private details"):
        agent()
    with pytest.raises(ValueError):
        lookup()
    assert len(traces) == 1
    assert "private details" not in json.dumps(traces)
    assert traces[0]["steps"][0]["error"] == "ValueError"
    assert traces[0]["metadata"]["completed"] is False


def test_upload_failure_preserves_result(recorder, monkeypatch, caplog):
    sdk, _ = recorder

    def broken(trace):
        raise RuntimeError("private upload error")

    monkeypatch.setattr(sdk, "upload_trace", broken)

    @sdk.record()
    def agent():
        return 42

    assert agent() == 42
    assert "could not upload" in caplog.text
    assert "private upload error" not in caplog.text


def test_nested_runs(recorder):
    sdk, traces = recorder

    @sdk.tool()
    def read():
        return 1

    @sdk.record()
    def inner():
        return 2

    @sdk.record()
    def outer():
        return read() + inner() + read()

    assert outer() == 4
    assert len(traces) == 1
    assert [s["action"] for s in traces[0]["steps"]] == ["read", "read"]
    spans = traces[0]["metadata"]["spans"]
    assert [s["name"] for s in spans] == ["outer", "read", "inner", "read"]
    assert spans[0]["parent_span_id"] is None
    assert all(s["parent_span_id"] == spans[0]["span_id"] for s in spans[1:])


def test_concurrent_agents(recorder):
    sdk, traces = recorder

    @sdk.tool()
    async def draft():
        await asyncio.sleep(0)

    @sdk.record()
    async def agent(count):
        for _ in range(count):
            await draft()
        return count

    async def run():
        return await asyncio.gather(agent(1), agent(3))

    assert asyncio.run(run()) == [1, 3]
    assert sorted(len(t["steps"]) for t in traces) == [1, 3]
    assert len({t["id"] for t in traces}) == 2


def test_parallel_delegation(recorder):
    sdk, traces = recorder

    @sdk.tool()
    async def fetch():
        await asyncio.sleep(0)

    @sdk.record("Research")
    async def researcher():
        await fetch()

    @sdk.record("Editor")
    async def editor():
        await fetch()

    @sdk.record("Manager")
    async def manager():
        await asyncio.gather(researcher(), editor())

    asyncio.run(manager())
    (trace,) = traces
    spans = trace["metadata"]["spans"]
    assert len(spans) == len({s["span_id"] for s in spans}) == 5
    by_id = {s["span_id"]: s for s in spans}
    assert {step["agent_name"] for step in trace["steps"]} == {"Research", "Editor"}
    for span in spans:
        assert span["status"] == "completed"
        assert span["duration_ms"] >= 0
        if span["kind"] == "tool":
            parent = by_id[span["parent_span_id"]]
            assert parent["parent_span_id"] == spans[0]["span_id"]
            assert parent["name"] == span["agent_name"]
            assert (
                next(s for s in trace["steps"] if s["id"] == span["step_id"])[
                    "agent_name"
                ]
                == parent["name"]
            )


def test_failed_delegation_restores_parent(recorder):
    sdk, traces = recorder

    @sdk.record()
    def worker():
        raise LookupError("private content")

    @sdk.tool()
    def delegate():
        worker()

    @sdk.tool()
    def retry():
        return 42

    @sdk.record()
    def manager():
        try:
            delegate()
        except LookupError:
            return retry()

    assert manager() == 42
    root, tool, child, recovery = traces[0]["metadata"]["spans"]
    assert child["parent_span_id"] == tool["span_id"]
    assert child["error_type"] == "LookupError"
    assert child["status"] == tool["status"] == "error"
    assert root["status"] == recovery["status"] == "completed"
    assert recovery["parent_span_id"] == root["span_id"]
    assert "private content" not in json.dumps(traces)


def test_separate_client_has_independent_root(recorder, monkeypatch):
    sdk, traces = recorder
    other = TraceVouchClient()
    separate = []
    monkeypatch.setattr(other, "upload_trace", separate.append)

    @other.record()
    def worker():
        return 1

    @sdk.record()
    def manager():
        return worker()

    assert manager() == 1
    assert traces[0]["id"] != separate[0]["id"]
    assert len(traces[0]["metadata"]["spans"]) == 1
    assert separate[0]["metadata"]["spans"][0]["parent_span_id"] is None


def test_unfinished_work_is_frozen(recorder):
    sdk, traces = recorder

    @sdk.tool()
    async def background():
        await asyncio.sleep(0)

    @sdk.record()
    async def manager():
        task = asyncio.create_task(background())
        await asyncio.sleep(0)
        return task

    async def run():
        task = await manager()
        await task

    asyncio.run(run())
    assert traces[0]["metadata"]["spans"][1]["status"] == "unfinished"
    assert traces[0]["steps"][0]["observation"] == {}
    assert traces[0]["metadata"]["completed"] is False
    assert traces[0]["metadata"]["spans"][0]["status"] == "unfinished"

    result = evaluate(
        traces[0], [{"op": "missing", "path": "steps.0.observation.signals.approved"}]
    )
    assert result["verdict"] == "unknown"
    assert result["evidence"][0]["reason"] == "incomplete_execution"


def test_recorder_duration_is_still_assertable(recorder):
    sdk, traces = recorder

    @sdk.tool()
    def draft():
        return True

    @sdk.record("Writer")
    def agent():
        draft()

    agent()
    agent()
    a, b = traces
    b["steps"][0]["observation"]["duration_ms"] = 1001
    b["metadata"]["spans"][-1]["duration_ms"] = 1001
    assert compare_with_baseline(b, a)["verdict"] == "pass"
    assert (
        evaluate(
            b, [{"path": "steps.0.observation.duration_ms", "op": "lt", "value": 1000}]
        )["verdict"]
        == "fail"
    )
