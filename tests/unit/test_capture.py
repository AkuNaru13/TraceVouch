import json
from unittest.mock import Mock

import pytest
from tracevouch_sdk import CaptureProfile, TraceVouchClient

from src.tracevouch.assertions import evaluate

PROFILE = CaptureProfile("review", ("approved", "signed"))


@pytest.mark.parametrize(
    "fields",
    [
        (),
        ("a",) * 2,
        ("api_key",),
        ("Password",),
        ("authToken",),
        ("nested.field",),
        "approved",
        ("1",),
        tuple(f"flag{i}" for i in range(13)),
    ],
)
def test_invalid_profile(fields):
    with pytest.raises(ValueError):
        CaptureProfile("review", fields)


def test_tool_privacy_and_checks():
    client = TraceVouchClient()
    client.upload_trace = Mock()
    payload = {"approved": False, "signed": 1, "note": "private", "other": True}

    @client.tool(capture=PROFILE)
    def approval():
        return payload

    @client.tool()
    def default():
        return payload

    @client.record()
    def agent():
        default()
        return approval()

    assert agent() is payload
    trace = client.upload_trace.call_args.args[0]
    assert "private" not in json.dumps(trace)
    assert "signals" not in trace["steps"][0]["observation"]
    obs = trace["steps"][1]["observation"]
    assert obs["signals"] == {"approved": False}
    assert obs["unavailable"] == ["signed"]
    rules = [
        {"path": "steps[1].observation.signals.approved", "op": "eq", "value": False},
        {"path": "steps.1.observation.signals.other", "op": "missing"},
        {"step_id": "tool-2", "path": "observation.signals.signed", "op": "missing"},
    ]
    result = evaluate(trace, rules)
    assert [r["status"] for r in result["results"]] == ["pass", "unknown", "unknown"]
    assert result["evidence"][1]["reason"] == "not_captured"


@pytest.mark.asyncio
async def test_async_capture_and_failure():
    client = TraceVouchClient()
    client.upload_trace = Mock()

    @client.tool(capture=PROFILE)
    async def check(fail):
        if fail:
            raise ValueError("private")
        return {"approved": True, "signed": "private"}

    @client.record()
    async def agent():
        await check(False)
        await check(True)

    with pytest.raises(ValueError, match="private"):
        await agent()
    trace = client.upload_trace.call_args.args[0]
    assert "private" not in json.dumps(trace)
    first, second, root = trace["steps"]
    assert root["id"] == "agent" and root["error"] == "ValueError"
    assert "signals" not in root["observation"]
    assert first["observation"]["signals"] == {"approved": True}
    assert second["observation"]["signals"] == {}
    assert second["error"] == "ValueError"


def test_no_coercion():
    class Custom(dict):
        def items(self):
            raise AssertionError

    assert PROFILE.snapshot(Custom(approved=True))["signals"] == {}
    assert (
        PROFILE.snapshot({"approved": {"private": True}, "signed": [True]})["signals"]
        == {}
    )
    with pytest.raises(TypeError):
        TraceVouchClient().tool(capture=True)
