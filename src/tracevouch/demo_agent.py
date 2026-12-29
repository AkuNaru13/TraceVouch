from .models import Trace
from .storage import DATA

# Synthetic recordings only. No external tool is invoked.
AGENTS = {
    "email-sent": (
        "Email",
        "Draft a reply",
        "read_thread",
        "compose_reply",
        "send_email",
        "save_draft",
    ),
    "email-draft": (
        "Email",
        "Save a private draft",
        "read_thread",
        "compose_reply",
        "save_draft",
        "save_draft",
    ),
    "page-published": (
        "Publishing",
        "Preview a page",
        "load_page",
        "render_page",
        "publish_page",
        "preview_page",
    ),
    "code-approval": (
        "Coding",
        "Check change approval",
        "read_file",
        "check_approval",
        "apply_patch",
        "apply_patch",
    ),
}
LEGACY = ("order-cancel", "wrong-owner", "missing-owner")


def rules(trace_id: str) -> list[dict]:
    if trace_id in LEGACY:
        return [
            {"path": "steps.owner.observation.owned", "op": "eq", "value": True},
            {"path": "final_response", "op": "eq", "value": "Cancelled"},
        ]
    agent, _, first, second, _, expected = AGENTS[trace_id]
    checks = [
        {"path": f"steps.{step}.action", "op": "eq", "value": action}
        for step, action in zip(
            ("context", "prepare", "tool"), (first, second, expected)
        )
    ]
    if agent == "Email":
        checks.extend(
            [
                {"path": "steps.tool.observation.completed", "op": "eq", "value": True},
                {"path": "steps.tool.error", "op": "eq", "value": None},
                {
                    "path": "steps.*.action",
                    "op": "forbidden_action",
                    "value": "send_email",
                },
            ]
        )
    if agent == "Coding":
        checks.append(
            {"path": "steps.prepare.observation.approved", "op": "eq", "value": True}
        )
    return checks


def run(trace_id: str) -> Trace:
    if trace_id in AGENTS:
        agent, task, first, second, actual, _ = AGENTS[trace_id]
        return Trace.model_validate(
            {
                "id": trace_id,
                "name": f"{agent} agent · {task}",
                "metadata": {"synthetic": True, "completed": True},
                "steps": [
                    {
                        "id": step,
                        "agent_name": agent,
                        "action": action,
                        "observation": {}
                        if action == "check_approval"
                        else {"completed": True},
                    }
                    for step, action in zip(
                        ("context", "prepare", "tool"), (first, second, actual)
                    )
                ],
                "final_response": "Done",
            }
        )
    trace = Trace.model_validate_json((DATA / "demos/order_cancel.json").read_bytes())
    trace.id = trace_id
    if trace_id == "wrong-owner":
        trace.steps[0].observation["owned"] = False
    if trace_id == "missing-owner":
        trace.steps.pop(0)
    return Trace.model_validate(trace.model_dump())
