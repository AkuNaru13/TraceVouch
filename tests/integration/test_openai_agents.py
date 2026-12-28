"""Exercise native SDK spans without a provider, credentials or external exporter."""

import json
from unittest.mock import Mock

import pytest
from tracevouch_sdk import TraceVouchClient

from src.tracevouch.models import Trace

sdk = pytest.importorskip("agents.tracing")


@pytest.fixture
def client():
    client = TraceVouchClient(agent_version="v3.1")
    client.upload_trace = Mock()
    previous = sdk.get_trace_processors()
    sdk.set_trace_processors([client.openai_agents_processor(rates={"local": (1, 2)})])
    try:
        yield client
    finally:
        sdk.set_trace_processors(list(previous))


def saved(client):
    client.upload_trace.assert_called_once()
    trace = client.upload_trace.call_args.args[0]
    Trace.model_validate(trace)
    assert trace["metadata"]["agent_version"] == "v3.1"
    assert "private" not in json.dumps(trace)
    assert trace["metadata"]["source"] == "openai_agents"
    return trace


def test_native_workflow(client):
    with sdk.trace("Review", metadata={"secret": "private"}):
        with sdk.agent_span("Editor"):
            with sdk.generation_span(
                model="local",
                input=[{"content": "private"}],
                usage={"input_tokens": 5, "output_tokens": 7},
            ):
                pass
            with sdk.function_span("check", input="private", output="private"):
                pass
            with sdk.handoff_span("Editor", "Reviewer"):
                pass
        with sdk.agent_span("Reviewer"), sdk.response_span() as response:
            response.span_data.usage = {"input_tokens": 3, "output_tokens": 8}
    trace = saved(client)
    root, agent, model, tool, handoff, reviewer, response = trace["metadata"]["spans"]
    assert agent["parent_span_id"] == reviewer["parent_span_id"] == root["span_id"]
    assert tool["parent_span_id"] == model["parent_span_id"] == agent["span_id"]
    assert handoff["name"] == "Handoff to Reviewer"
    assert response["agent_name"] == "Reviewer"
    assert response["model_calls"][0]["input_count"] == 3
    assert model["model_calls"] == [
        {
            "model": "local",
            "input_count": 5,
            "output_count": 7,
            "input_per_million": 1,
            "output_per_million": 2,
        }
    ]


def test_tool_error_and_bad_usage(client):
    with sdk.trace("Check"):
        with sdk.function_span("deny") as tool:
            tool.set_error({"message": "private", "data": None})
        with sdk.generation_span(usage={"input_tokens": -1}):
            pass
    trace = saved(client)
    assert trace["steps"][0]["error"] == "SpanError"
    assert trace["metadata"]["spans"][-1]["partial_usage"]


def test_unfinished_and_late_callbacks(client):
    with sdk.trace("Interrupted") as workflow:
        child = sdk.function_span("pending")
        child.start()
    child.finish()
    sdk.get_trace_processors()[0].on_trace_end(workflow)
    trace = saved(client)
    assert not trace["metadata"]["completed"]
    assert trace["metadata"]["spans"][1]["status"] == "unfinished"


def test_interleaved(client):
    with sdk.trace("One"):
        with sdk.trace("Two"), sdk.function_span("inner"):
            pass
        with sdk.function_span("outer"):
            pass
    assert [
        (call.args[0]["name"], call.args[0]["steps"][0]["action"])
        for call in client.upload_trace.call_args_list
    ] == [("Two", "inner"), ("One", "outer")]


def test_upload_failure(client, caplog):
    client.upload_trace.side_effect = RuntimeError("private")
    with sdk.trace("Local"):
        pass
    assert "upload failed" in caplog.text
    assert "private" not in caplog.text


def test_generation_partial_usage_keeps_valid_count(client):
    with (
        sdk.trace("Partial"),
        sdk.generation_span(model="demo", usage={"input_tokens": 8}),
    ):
        pass
    span = saved(client)["metadata"]["spans"][-1]
    assert span["partial_usage"] and span["partial_calls"][0]["input_count"] == 8
    assert "output_count" not in span["partial_calls"][0]
