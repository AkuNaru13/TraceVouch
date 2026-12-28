"""Run with the optional SDK extras installed. No model provider required."""

import asyncio
import json
from unittest.mock import Mock
from uuid import uuid4

import pytest
from tracevouch_sdk import TraceVouchClient

from src.tracevouch.models import Trace

pytest.importorskip("langchain_core")
from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda
from langchain_core.tools import tool


@tool
def lookup(value: str) -> str:
    """Synthetic local lookup."""
    return value.upper()


@pytest.fixture
def client():
    sdk = TraceVouchClient(agent_version="v3.1")
    sdk.upload_trace = Mock()
    return sdk


def captured(client):
    client.upload_trace.assert_called_once()
    trace = client.upload_trace.call_args.args[0]
    Trace.model_validate(trace)
    assert trace["metadata"]["agent_version"] == "v3.1"
    assert "private" not in json.dumps(trace).lower()
    return trace


def test_chain_tool_model(client):
    model = FakeMessagesListChatModel(
        responses=[
            AIMessage(
                content="private response",
                usage_metadata={
                    "input_tokens": 4,
                    "output_tokens": 3,
                    "total_tokens": 7,
                },
            )
        ]
    )
    chain = lookup | model.with_config(metadata={"ls_model_name": "local"})
    handler = client.langchain_callback(rates={"local": (2, 4)})
    result = chain.invoke(
        "private prompt", config={"callbacks": [handler], "run_name": "Review"}
    )
    assert result.content == "private response"
    trace = captured(client)
    assert trace["name"] == "Review"
    assert trace["metadata"]["source"] == "langchain"
    root, tool_span, chat = trace["metadata"]["spans"]
    assert tool_span["parent_span_id"] == chat["parent_span_id"] == root["span_id"]
    assert tool_span["name"] == "lookup"
    assert chat["kind"] == "model"
    assert chat["model_calls"] == [
        {
            "model": "local",
            "input_count": 4,
            "output_count": 3,
            "input_per_million": 2,
            "output_per_million": 4,
        }
    ]


def test_error_and_reuse(client):
    handler = client.langchain_callback()

    def fail(value):
        raise RuntimeError("private failure")

    with pytest.raises(RuntimeError, match="private"):
        RunnableLambda(fail).invoke("private", config={"callbacks": [handler]})
    assert captured(client)["metadata"]["error_type"] == "RuntimeError"
    client.upload_trace.reset_mock()
    lookup.invoke("private", config={"callbacks": [handler]})
    assert captured(client)["steps"][0]["action"] == "lookup"


def test_cancel_and_late_end(client):
    cb = client.langgraph_callback()
    root, child = uuid4(), uuid4()
    cb.on_chain_start(None, {}, run_id=root)
    cb.on_tool_start({"name": "lookup"}, "private", run_id=child, parent_run_id=root)
    cb.on_chain_error(asyncio.CancelledError(), run_id=root)
    cb.on_tool_end("private", run_id=child)
    assert captured(client)["metadata"]["spans"][1]["status"] == "unfinished"
    assert not cb._active


def test_upload_failure(client, caplog):
    client.upload_trace.side_effect = RuntimeError("private")
    assert (
        lookup.invoke("abc", config={"callbacks": [client.langchain_callback()]})
        == "ABC"
    )
    assert "upload failed" in caplog.text and "private" not in caplog.text


@pytest.mark.asyncio
async def test_concurrent_graphs(client):
    graph = pytest.importorskip("langgraph.graph")
    builder = graph.StateGraph(dict)

    async def inspect_state(state):
        return {"value": await lookup.ainvoke(state["value"])}

    builder.add_node("inspect", inspect_state)
    builder.set_entry_point("inspect")
    builder.set_finish_point("inspect")
    app = builder.compile()
    cb = client.langgraph_callback()
    results = await asyncio.gather(
        *(
            app.ainvoke(
                {"value": "private"}, config={"callbacks": [cb], "run_name": name}
            )
            for name in ["First", "Second"]
        )
    )
    assert results == [{"value": "PRIVATE"}] * 2
    assert client.upload_trace.call_count == 2
    traces = [item.args[0] for item in client.upload_trace.call_args_list]
    assert {t["name"] for t in traces} == {"First", "Second"}
    for trace in traces:
        Trace.model_validate(trace)
        assert "private" not in json.dumps(trace).lower()
        assert trace["metadata"]["source"] == "langgraph"
        root, node, action = trace["metadata"]["spans"]
        assert node["parent_span_id"] == root["span_id"]
        assert action["parent_span_id"] == node["span_id"]
        assert action["agent_name"] == "inspect"
    assert not cb._active


def test_native_agent_persists_usage(client):
    agents = pytest.importorskip("langchain.agents")
    from fastapi.testclient import TestClient

    from src.api.main import app

    model = FakeMessagesListChatModel(
        responses=[
            AIMessage(
                content="private reply",
                usage_metadata={
                    "input_tokens": 10,
                    "output_tokens": 3,
                    "total_tokens": 13,
                },
            )
        ]
    )
    agent = agents.create_agent(model=model, tools=[])
    with TestClient(app, headers=client.headers) as api:

        def upload(trace):
            response = api.post("/traces", json=trace)
            response.raise_for_status()

        client.upload_trace.side_effect = upload
        agent.invoke(
            {"messages": [{"role": "user", "content": "private input"}]},
            config={"callbacks": [client.langchain_callback()]},
        )
        trace = captured(client)
        saved = api.get("/traces/" + trace["id"]).json()
        assert saved["metadata"]["source"] == "langchain"
        assert (
            sum(
                call["input_count"]
                for span in saved["metadata"]["spans"]
                for call in span.get("model_calls", [])
            )
            == 10
        )


def test_failed_tool(client):
    @tool
    def broken(value: str) -> str:
        """Synthetic failure."""
        raise ValueError("private error")

    with pytest.raises(ValueError):
        broken.invoke("private", config={"callbacks": [client.langchain_callback()]})
    trace = captured(client)
    assert len(trace["steps"]) == 1
    assert trace["steps"][0]["error"] == "ValueError"


def test_missing_prompt_tokens_preserves_completion(client):
    handler = client.langchain_callback()
    uid = uuid4()
    handler.on_llm_start({"name": "demo"}, ["synthetic"], run_id=uid)
    handler.on_llm_end(
        Mock(llm_output={"token_usage": {"completion_tokens": 4}}), run_id=uid
    )
    span = captured(client)["metadata"]["spans"][0]
    assert span["partial_usage"]
    assert span["partial_calls"] == [{"model": "demo", "output_count": 4}]
