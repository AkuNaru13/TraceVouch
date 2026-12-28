import json
import sys

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.cli.__main__ import main
from src.tracevouch.regression import create_baseline, run_regression
from src.tracevouch.replay import compare_with_baseline


def trace(key, observation="ok", reply="done"):
    return {
        "id": key,
        "name": "Review",
        "steps": [
            {
                "id": "first",
                "agent_name": "writer",
                "action": "draft",
                "observation": observation,
                "error": None,
            }
        ],
        "final_response": reply,
    }


@pytest.mark.parametrize("field", ["observation", "reply"])
def test_masked_regression(field, tmp_path, monkeypatch, capsys):
    def sample(value):
        return trace("sample", **{field: [{"password": value}]})

    create_baseline(sample("private-one"))
    for value in ("private-one", "private-two"):
        report = run_regression("sample", sample(value))
        assert report["verdict"] == "unknown"
        assert "private-" not in json.dumps(report)
    path = tmp_path / "trace.json"
    path.write_text(json.dumps(sample("private-two")))
    monkeypatch.setattr(sys, "argv", ["cli", "regression", "sample", str(path)])
    assert main() == 2
    assert "private-" not in capsys.readouterr().out


@pytest.mark.parametrize(
    ("candidate", "expected"),
    [
        (trace("b"), "pass"),
        (trace("b", reply="changed"), "fail"),
        (trace("b", observation={"token": "private-value"}), "unknown"),
        (trace("b", reply={"token": "private-value"}), "unknown"),
        (dict(trace("b"), metadata={"completed": False}), "unknown"),
    ],
)
def test_api_matches_cli(candidate, expected):
    baseline = trace("a")
    create_baseline(baseline)
    with TestClient(app) as client:
        url = "/traces/a/compare/b"
        assert client.get(url).status_code == 401
        client.headers.update({"X-API-KEY": "dev-secret-token"})
        assert client.get(url).status_code == 404
        for row in (baseline, candidate):
            assert client.post("/traces", json=row).status_code == 201
        response = client.get(url)
        assert response.status_code == 200
        assert "private-value" not in response.text
        actual = response.json()["comparison"]
        assert actual == run_regression("a", candidate)
        assert actual["verdict"] == expected


def test_visible_failure_survives_masking():
    a = trace("a", {"password": "private-one"})
    b = trace("b", {"password": "private-two"})
    b["steps"][0]["action"] = "send"
    result = compare_with_baseline(b, a)
    assert result["verdict"] == "unknown"
    assert result["steps"][0]["fields"]["action"] == "fail"
    assert result["steps"][0]["fields"]["observation"] == "unknown"
    assert result["changed"][0]["id"] == "first"
    assert "private-" not in json.dumps(result)


def recorded(key, duration):
    row = trace(key, {"completed": True, "duration_ms": duration})
    row["metadata"] = {
        "spans": [
            {
                "step_id": "first",
                "duration_ms": duration,
                "name": "draft",
                "agent_name": "writer",
                "kind": "tool",
                "span_id": "a",
                "start_ms": 0,
                "parent_span_id": None,
                "status": "completed",
            }
        ]
    }
    return row


def test_only_recorder_timing_is_ignored():
    a, b = recorded("a", 10), recorded("b", 11)
    assert compare_with_baseline(b, a)["verdict"] == "pass"
    assert b["steps"][0]["observation"]["duration_ms"] == 11
    b["steps"][0]["observation"]["completed"] = False
    assert compare_with_baseline(b, a)["verdict"] == "fail"
    for row in (a, b):
        row.pop("metadata")
        row["steps"][0]["observation"]["completed"] = True
    assert compare_with_baseline(b, a)["verdict"] == "fail"


def test_nested_business_timing_and_masking_still_count():
    a, b = recorded("a", 10), recorded("b", 11)
    for row, n in [(a, 1), (b, 2)]:
        row["steps"][0]["observation"]["business"] = {"duration_ms": n}
    assert compare_with_baseline(b, a)["verdict"] == "fail"
    b["steps"][0]["observation"]["business"] = {"password": "secret"}
    assert compare_with_baseline(b, a)["verdict"] == "unknown"
