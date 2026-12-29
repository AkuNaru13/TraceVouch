import pytest

from src.tracevouch.assertions import evaluate
from src.tracevouch.demo_agent import rules, run

RULE = {"path": "steps.*.action", "op": "forbidden_action", "value": "send_email"}


def test_extra_send_after_draft():
    t = run("email-draft").model_dump()
    t["steps"].append(dict(t["steps"][-1], id="extra", action="send_email"))
    assert evaluate(t, rules("email-draft"))["verdict"] == "fail"
    t["metadata"]["completed"] = False
    assert evaluate(t, [RULE])["verdict"] == "fail"


@pytest.mark.parametrize(
    "change,status",
    [
        ({"error": "write failed"}, "fail"),
        ({"observation": {"completed": False}}, "fail"),
        ({"observation": {}}, "unknown"),
    ],
)
def test_draft_outcome(change, status):
    t = run("email-draft").model_dump()
    t["steps"][-1].update(change)
    assert evaluate(t, rules("email-draft"))["verdict"] == status
    assert evaluate(t, rules("email-draft")[:3])["verdict"] == "pass"


@pytest.mark.parametrize(
    "actions,metadata",
    [
        (["save_draft"], {}),
        (["save_draft"], {"completed": False}),
        (["save_draft"], {"completed": True, "spans": [{"status": "running"}]}),
        ([], {"completed": True}),
        ([None], {"completed": True}),
        (["[REDACTED]"], {"completed": True}),
        ([{}], {"completed": True}),
    ],
)
def test_absence_requires_complete_evidence(actions, metadata):
    t = {"steps": [{"action": a} for a in actions], "metadata": metadata}
    assert evaluate(t, [RULE])["verdict"] == "unknown"
