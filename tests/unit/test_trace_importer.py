import json
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from tracevouch_sdk import TraceVouchClient

from src.api.main import app
from src.tracevouch import storage
from src.tracevouch.demo_agent import run

client = TestClient(app, headers={"X-API-KEY": "dev-secret-token"})


def test_processed_trace_size_includes_generated_timestamps():
    from src.api.main import inspect_trace

    payload = run("test").model_dump()
    payload["metadata"] = {}
    payload["final_response"] = ""
    with patch("src.tracevouch.execution.datetime") as clock:
        clock.now.return_value.isoformat.return_value = "2026-01-01T00:00:00+00:00"
        size = len(inspect_trace(payload).model_dump_json().encode())
        payload["final_response"] = "a" * (102400 - size)
        assert client.post("/traces/validate", json=payload).json()["valid"]
        oversized_copy = {**payload, "id": "x" * 100}
        response = client.post("/traces", json=oversized_copy)
        assert response.status_code == 422 and "100 KiB" in response.json()["detail"]
        payload["final_response"] += "a"
        result = client.post("/traces/validate", json=payload).json()
    assert not result["valid"] and not result["redacted"]
    assert "100 KiB" in result["errors"][0] and "timestamps" in result["errors"][0]
    assert not storage.DB.exists()


def test_duplicate_sample_cannot_overwrite_original():
    sample = json.loads(Path("frontend/public/sample.json").read_text(encoding="utf8"))
    assert client.post("/traces", json=sample).status_code == 201
    url = "/traces/" + sample["id"]
    original = client.get(url).json()
    modified = {**sample, "final_response": "Changed response"}
    preview = client.post("/traces/validate", json=modified).json()
    assert preview["valid"]
    assert client.post("/traces", json=preview["redacted"]).status_code == 409
    copy = {**preview["redacted"], "id": str(uuid4())}
    assert client.post("/traces", json=copy).status_code == 201
    assert client.get(url).json() == original
    assert client.get("/traces/" + copy["id"]).json()["final_response"] == "Changed response"


def test_json_redaction():
    trace = run("test").model_dump()
    trace["metadata"] = {"items": [{"Authorization": "synthetic-value"}]}
    result = client.post("/traces/validate", json=trace).json()
    assert result == {
        "valid": True,
        "errors": [],
        "redacted": {**trace, "metadata": {"items": [{"Authorization": "[REDACTED]"}]}},
    }
    assert not storage.DB.exists()


def test_invalid_json_shape():
    for data in [{}, {"steps": "bad"}, {"allow_empty": True}]:
        result = client.post("/traces/validate", json=data).json()
        assert not result["valid"] and result["errors"] and result["redacted"] == {}
    assert TestClient(app).post("/traces/validate", json={}).status_code == 401


def test_csv_summary():
    sdk = TraceVouchClient()
    text = 'step_id,agent_name,action,observation,expected_verdict\n,A,"read, then write",ok,pass\n2,B,read,done,fail\n'
    assert sdk.import_trace_csv(text) == {
        "rows": 2,
        "valid": 2,
        "invalid": 0,
        "errors": [],
    }
    result = sdk.import_trace_csv(
        "a,A,read,ok,pass\na,A,write,ok,fail\nb,,read,no,other\nx,y"
    )
    assert (result["rows"], result["valid"], result["invalid"]) == (4, 1, 3)
    assert len(result["errors"]) == 3
    assert sdk.import_trace_csv('a,A,"broken')["invalid"] == 1


@patch("tracevouch_sdk.client.httpx.request")
def test_sdk_validation(request):
    expected = {"valid": False, "errors": ["missing"], "redacted": {}}
    request.return_value.json.return_value = expected
    assert TraceVouchClient(api_key="custom").validate_trace({}) == expected
    assert request.call_args.args[1].endswith("/traces/validate")
    assert request.call_args.kwargs["headers"] == {"X-API-KEY": "custom"}
