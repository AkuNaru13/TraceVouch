from unittest.mock import Mock

import pytest
from tracevouch_sdk import TraceVouchClient


@pytest.mark.parametrize("version", [None, "v2.0.0-rc.1+abc", "build_2", "a" * 64])
def test_versioned_recording(version):
    sdk = TraceVouchClient(agent_version=version)
    sdk.upload_trace = Mock()

    @sdk.record("Child")
    def child():
        return True

    @sdk.record("Coordinator")
    def run():
        return child()

    assert run()
    sdk.upload_trace.assert_called_once()
    trace = sdk.upload_trace.call_args.args[0]
    metadata = trace["metadata"]
    assert metadata.get("agent_version") == version
    assert ("agent_version" in metadata) == (version is not None)
    assert len(metadata["spans"]) == 2


@pytest.mark.parametrize(
    "version", ["", "v 2", "v2\n", "v/2", "a" * 65, 1, "*", "<img>"]
)
def test_invalid_version(version):
    with pytest.raises(ValueError):
        TraceVouchClient(agent_version=version)


def test_manual_upload_keeps_original_version():
    sdk = TraceVouchClient(agent_version="current")
    sdk._request = Mock()
    sdk.upload_trace({"metadata": {"agent_version": "original"}})
    assert (
        sdk._request.call_args.kwargs["json"]["metadata"]["agent_version"] == "original"
    )
    sdk.upload_trace({"metadata": {}})
    assert sdk._request.call_args.kwargs["json"]["metadata"] == {}
