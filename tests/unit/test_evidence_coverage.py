import pytest

from src.tracevouch.assertions import evaluate


def missing(path, **metadata):
    trace = {
        "steps": [{"id": "review", "observation": {"approved": False}}],
        "metadata": metadata,
    }
    return evaluate(trace, [{"op": "missing", "path": path}])


@pytest.mark.parametrize(
    "path",
    [
        "steps.0.observation.approved.extra",
        "steps..action",
        "steps[0.action",
        "steps[0]action",
        "steps[].action",
        "steps[-1].action",
        "steps.0.observation.",
    ],
)
def test_invalid_path_never_passes(path):
    result = missing(path)
    assert result["verdict"] == "unknown"
    assert result["evidence"][0]["reason"] == "invalid_path"


@pytest.mark.parametrize("value", [None, True, 0, "text"])
def test_scalar_descent_is_unknown(value):
    result = evaluate({"value": value}, [{"path": "value.field", "op": "missing"}])
    assert result["verdict"] == "unknown"
    assert result["results"][0]["actual"] is None


@pytest.mark.parametrize(
    "metadata",
    [
        {"completed": False},
        {"completed": True, "spans": [{"status": "unfinished"}]},
        {"spans": [{"status": "running"}]},
        {"spans": [{"missing_parent_id": "waiting"}]},
    ],
)
def test_partial_trace_cannot_prove_absence(metadata):
    result = missing("steps[0].observation.denied", **metadata)
    assert result["verdict"] == "unknown"
    assert result["evidence"][0]["reason"] == "incomplete_execution"


def test_missing_parent_is_not_a_missing_leaf():
    assert missing("steps.4.observation.approved")["verdict"] == "unknown"
    assert missing("steps.review.observation.signed")["verdict"] == "pass"
    assert missing("steps[0].observation.approved")["verdict"] == "fail"
    assert missing("steps[0].observation.signed", completed=True)["verdict"] == "pass"


def test_known_outcomes_and_unknown_stay_distinct():
    result = evaluate(
        {"metadata": {"completed": False}, "action": "send"},
        [
            {"path": "action", "op": "eq", "value": "draft"},
            {"path": "action", "op": "missing"},
            {"path": "approval", "op": "missing"},
        ],
    )
    assert [r["status"] for r in result["results"]] == ["fail", "fail", "unknown"]
    assert result["verdict"] == "unknown"


def test_incomplete_run_does_not_turn_known_facts_into_overall_pass():
    result = evaluate(
        {
            "action": "draft",
            "metadata": {"completed": True, "spans": [{"status": "unfinished"}]},
        },
        [{"path": "action", "op": "eq", "value": "draft"}],
    )
    assert result["results"][0]["status"] == "pass"
    assert result["verdict"] == "unknown"
    assert result["reason"] == "incomplete_execution"


def test_incomplete_run_preserves_direct_failure():
    result = evaluate(
        {"action": "send", "metadata": {"completed": False}},
        [{"path": "action", "op": "eq", "value": "draft"}],
    )
    assert result["verdict"] == "fail"
