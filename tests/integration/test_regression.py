import pytest

from src.tracevouch.assertions import evaluate
from src.tracevouch.demo_agent import run
from src.tracevouch.execution import run_scenario
from src.tracevouch.regression import create_baseline, run_regression


@pytest.mark.parametrize(
    "key,status",
    [("order-cancel", "pass"), ("wrong-owner", "fail"), ("missing-owner", "unknown")],
)
def test_demo(key, status):
    baseline = create_baseline(run("order-cancel").model_dump())
    trace = run_scenario(run(key).model_dump())
    assert len(trace.metadata["step_timestamps"]) == len(trace.steps)
    assert (
        evaluate(
            trace.model_dump(),
            [{"op": "eq", "path": "steps.owner.observation.owned", "value": True}],
        )["verdict"]
        == status
    )
    assert run_regression(baseline, trace.model_dump())["verdict"] == (
        "pass" if status == "pass" else "fail"
    )


@pytest.mark.parametrize(
    "key,status,actual,expected",
    [
        ("email-sent", "fail", "send_email", "save_draft"),
        ("email-draft", "pass", "save_draft", "save_draft"),
        ("page-published", "fail", "publish_page", "preview_page"),
        ("code-approval", "unknown", "apply_patch", "apply_patch"),
    ],
)
def test_agent_actions(key, status, actual, expected):
    from src.tracevouch.demo_agent import rules

    trace = run(key).model_dump()
    assert trace["final_response"] == "Done"
    result = evaluate(trace, rules(key))
    assert result["verdict"] == status
    assert result["results"][2]["actual"] == actual
    assert result["results"][2]["expected"] == expected
    if status == "unknown":
        assert not result["results"][-1]["evidence"]["present"]
