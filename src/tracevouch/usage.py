"""Monthly estimates over retained recordings in the current workspace."""

import json
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal

from pydantic import Field, field_validator

from src.sdk.tracevouch_sdk.usage import cost

from .models import Model
from .storage import get_connection


class Budget(Model):
    agent: str | None = Field(default=None, min_length=1, max_length=128)
    monthly_usd: float | None = Field(gt=0, le=1_000_000_000)
    warning_percent: int = Field(default=80, ge=1, le=100)

    @field_validator("agent")
    @classmethod
    def valid_agent(cls, v):
        if v is not None and not v.strip():
            raise ValueError("Agent name cannot be blank")
        return v

    @field_validator("monthly_usd")
    @classmethod
    def cents_only(cls, v):
        if v is not None and Decimal(str(v)).as_tuple().exponent < -2:
            raise ValueError("Use whole cents")
        return v


def configure(budget):
    name = budget.agent or ""
    with closing(get_connection()) as db, db:
        if budget.monthly_usd is None:
            db.execute("DELETE FROM usage_budgets WHERE agent=?", (name,))
        else:
            db.execute(
                "INSERT OR REPLACE INTO usage_budgets VALUES(?,?,?)",
                (
                    name,
                    int(Decimal(str(budget.monthly_usd)) * 100),
                    budget.warning_percent,
                ),
            )


def calls(metadata):
    spans = metadata.get("spans")
    if not isinstance(spans, list):
        return
    for span in spans:
        if not isinstance(span, dict) or not {
            "model_calls",
            "partial_usage",
            "partial_calls",
        }.intersection(span):
            continue
        marker = span.get("partial_usage", False)
        if type(marker) is not bool:
            raise ValueError("partial_usage must be a Boolean")
        agent = span.get("agent_name", "unspecified" if marker else None)
        if not isinstance(agent, str) or not agent.strip() or len(agent) > 128:
            raise ValueError("Model usage requires an agent name")
        complete = span.get("model_calls", [])
        partial = span.get("partial_calls", [])
        if (
            not isinstance(complete, list)
            or not isinstance(partial, list)
            or len(complete) + len(partial) > 10000
        ):
            raise ValueError("Supply a list of up to 10000 model calls")
        if marker and not partial:
            # Legacy adapters recorded a marker without any surviving counts.
            partial = [
                {
                    "model": span.get("name")
                    if span.get("kind") == "model" and span.get("name")
                    else "unspecified"
                }
            ]
        for call in complete:
            yield agent, call, cost(call), False
        for call in partial:
            yield agent, call, cost(call, partial=True), True


def totals():
    return {
        "input_tokens": 0,
        "output_tokens": 0,
        "calls": 0,
        "unpriced": 0,
        "partial": 0,
        "estimated_usd": Decimal(0),
    }


def add(row, call, amount, partial):
    row["input_tokens"] += call.get("input_count", 0)
    row["output_tokens"] += call.get("output_count", 0)
    row["calls"] += 1
    if partial:
        row["partial"] += 1
        for side in ("input", "output"):
            if side + "_count" not in call:
                key = "missing_" + side
                row[key] = row.get(key, 0) + 1
    elif amount is None:
        row["unpriced"] += 1
    if amount is not None:
        row["estimated_usd"] += amount


def apply_budget(row, cents, warning, skipped=0):
    limit = Decimal(cents) / 100
    spend = row["estimated_usd"]
    row["budget"] = {"monthly_usd": limit, "warning_percent": warning}
    row["status"] = (
        "reached"
        if spend >= limit
        else "warning"
        if spend * 100 >= limit * warning
        else "incomplete"
        if row["unpriced"] or row["partial"] or skipped
        else "below"
    )


def summary():
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    total = totals()
    demo = totals()
    demo_agents = {}
    agents = {}
    models = {}
    skipped = 0
    with closing(get_connection()) as db:
        db.execute("BEGIN")
        for (payload,) in db.execute(
            "SELECT payload FROM traces WHERE substr(json_extract(payload,'$.metadata.saved_at'),1,7)=?",
            (month,),
        ):
            metadata = json.loads(payload).get("metadata", {})
            if not str(metadata.get("saved_at", "")).startswith(month + "-"):
                continue
            try:
                entries = list(calls(metadata))
            except ValueError:
                # Older imported traces may use an unrelated metadata format.
                skipped += 1
                continue
            for agent, call, amount, partial in entries:
                if metadata.get("synthetic") is True and call["model"] == "synthetic-demo":
                    add(demo, call, amount, partial)
                    add(demo_agents.setdefault(agent, totals()), call, amount, partial)
                    continue
                add(total, call, amount, partial)
                add(agents.setdefault(agent, totals()), call, amount, partial)
                add(models.setdefault(call["model"], totals()), call, amount, partial)
        for name, cents, warning in db.execute(
            "SELECT agent,cents,warning FROM usage_budgets"
        ):
            row = agents.setdefault(name, totals()) if name else total
            apply_budget(row, cents, warning, skipped)
    return {
        "month": month,
        "currency": "USD",
        "total": total,
        "demo": {
            "total": demo,
            "agents": [dict(name=k, **v) for k, v in sorted(demo_agents.items())],
        },
        "skipped": skipped,
        "agents": [dict(name=k, **v) for k, v in sorted(agents.items())],
        "models": [dict(name=k, **v) for k, v in sorted(models.items())],
    }
