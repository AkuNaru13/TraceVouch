"""Stored scenario fixtures. No recorded action is executed."""

import json
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
from typing import Literal
from uuid import uuid4

from pydantic import Field, field_validator

from .models import Model, Step, redact_secrets
from .storage import get_connection, next_position, page_result

Verdict = Literal["pass", "fail", "unknown"]


class ScenarioStep(Step):
    expected_verdict: Verdict

    @field_validator("id", "agent_name")
    @classmethod
    def not_blank(cls, value):
        if len(value) > 256:
            raise ValueError("Use up to 256 characters")
        if not value.strip():
            raise ValueError("Required")
        return value


class Scenario(Model):
    id: str = Field(
        default_factory=lambda: uuid4().hex, pattern=r"^[a-zA-Z0-9_-]{1,100}$"
    )
    name: str = Field(min_length=1, max_length=150)
    description: str = Field(default="", max_length=16384)
    steps: list[ScenarioStep] = Field(min_length=1, max_length=10000)

    @field_validator("name", mode="before")
    @classmethod
    def normalize(cls, value):
        return value.strip() if isinstance(value, str) else value

    @field_validator("steps")
    @classmethod
    def unique(cls, steps):
        if len({s.id for s in steps}) != len(steps):
            raise ValueError("Duplicate step ID")
        return steps


class RevisionConflict(Exception):
    pass


def _revision(c, id):
    row = c.execute(
        "SELECT revision FROM current_scenarios WHERE id=?", (id,)
    ).fetchone()
    return row[0] if row else None


def _guard(c, id, expected):
    if expected is not None:
        c.execute("BEGIN IMMEDIATE")
        current = _revision(c, id)
        if current is not None and current != expected:
            raise RevisionConflict


def save(item: Scenario, *, create: bool, expected_revision=None):
    clean = Scenario.model_validate(redact_secrets(item.model_dump()))
    if create:
        clean.id = uuid4().hex
    values = (clean.name.casefold(), clean.model_dump_json(), clean.id)
    with closing(get_connection()) as c, c:
        _guard(c, clean.id, expected_revision)
        if create:
            c.execute(
                "INSERT INTO scenarios(rowid,name_key,payload,id) VALUES(?,?,?,?)",
                (next_position(c), *values),
            )
        elif not c.execute(
            "UPDATE scenarios SET name_key=?,payload=? WHERE id=?", values
        ).rowcount:
            return None
        if expected_revision is not None:
            return {"scenario": clean, "revision": _revision(c, id=clean.id)}
    return clean


def remove(id, expected_revision=None):
    with closing(get_connection()) as c, c:
        _guard(c, id, expected_revision)
        return c.execute("DELETE FROM scenarios WHERE id=?", (id,)).rowcount


def _read_scenario(payload):
    return Scenario.model_validate(redact_secrets(json.loads(payload)))


def list_all(limit=None, offset=0, with_revision=False, cursor=None):
    ceiling = cursor - 1 if cursor else 2**63 - 1
    size = -1 if limit is None else limit + int(cursor is not None)
    with closing(get_connection()) as c:
        rows = c.execute(
            "SELECT seq,payload,revision FROM current_scenarios WHERE seq<=? ORDER BY seq DESC LIMIT ? OFFSET ?"
            if with_revision
            else "SELECT rowid,payload FROM scenarios WHERE rowid<=? ORDER BY rowid DESC LIMIT ? OFFSET ?",
            (ceiling, size, offset),
        ).fetchall()
    items = [
        {"scenario": _read_scenario(row[1]), "revision": row[2]}
        if with_revision
        else _read_scenario(row[1])
        for row in rows[:limit]
    ]
    return items if cursor is None else page_result(rows, items, limit)


def observed(step):
    if step.error:
        return "fail"
    value = step.observation
    if isinstance(value, dict):
        value = value.get("verdict")
    if isinstance(value, str) and value.strip().lower() in ("pass", "fail", "unknown"):
        return value.strip().lower()
    return "unknown"


def get(id):
    with closing(get_connection()) as c:
        row = c.execute("SELECT payload FROM scenarios WHERE id=?", (id,)).fetchone()
    return _read_scenario(row[0]) if row else None


def revisions(id, limit=50, offset=0):
    with closing(get_connection()) as c:
        rows = c.execute(
            "SELECT revision,json_extract(payload,'$.name'),json_array_length(payload,'$.steps') "
            "FROM scenario_versions WHERE scenario_id=? ORDER BY revision DESC LIMIT ? OFFSET ?",
            (id, limit, offset),
        )
        return [
            {"revision": n, "name": name, "steps": count} for n, name, count in rows
        ]


def snapshot(id, revision=None):
    with closing(get_connection()) as c:
        return _snapshot(c, id, revision)


def _snapshot(c, id, revision):
    row = c.execute(
        """SELECT revision,payload FROM scenario_versions
        WHERE scenario_id=? AND (? IS NULL OR revision=?)
        ORDER BY revision DESC LIMIT 1""",
        (id, revision, revision),
    ).fetchone()
    if not row:
        return None
    return {
        "revision": row[0],
        "sha256": sha256(row[1].encode()).hexdigest(),
        "scenario": _read_scenario(row[1]),
    }


def run(id, revision=None, *, expected_revision=None):
    with closing(get_connection()) as c, c:
        c.execute("BEGIN IMMEDIATE")
        return _record(c, id, revision, expected_revision)


def run_batch(ids, revisions=None):
    results = []
    with closing(get_connection()) as c, c:
        c.execute("BEGIN IMMEDIATE")
        for id in ids:
            report = _record(
                c, id, None, revisions[id] if revisions is not None else None
            )
            if report is None:
                c.rollback()
                return None
            result = {"id": id, "verdict": report["verdict"]}
            if revisions is not None:
                result.update(revision=report["revision"], matched=report["matched"])
            results.append(result)
    return results


def _record(c, id, revision, expected_revision):
    started = datetime.now(timezone.utc).isoformat()
    version = _snapshot(c, id, revision)
    if not version:
        return None
    if expected_revision is not None and version["revision"] != expected_revision:
        raise RevisionConflict
    item = version["scenario"]
    results = []
    for step in item.steps:
        actual = observed(step)
        results.append(
            {
                "id": step.id,
                "expected": step.expected_verdict,
                "actual": actual,
                "matched": actual == step.expected_verdict,
            }
        )
    statuses = {r["actual"] for r in results}
    verdict = (
        "unknown" if "unknown" in statuses else "fail" if "fail" in statuses else "pass"
    )
    report = {
        "run_id": uuid4().hex,
        "started_at": started,
        "scenario_id": id,
        "revision": version["revision"],
        "sha256": version["sha256"],
        "verdict": verdict,
        "matched": all(r["matched"] for r in results),
        "results": results,
    }
    c.execute(
        "INSERT INTO scenario_runs(run_id,scenario_id,started_at,report) VALUES(?,?,?,?)",
        (report["run_id"], id, started, json.dumps(report)),
    )
    return report


def run_history(id, limit, offset):
    with closing(get_connection()) as c:
        rows = c.execute(
            """
            SELECT run_id,started_at,json_extract(report,'$.revision'),
                   json_extract(report,'$.verdict'),json_extract(report,'$.matched')
            FROM scenario_runs WHERE scenario_id=?
            ORDER BY started_at DESC,rowid DESC LIMIT ? OFFSET ?
        """,
            (id, limit, offset),
        )
        return [
            {
                "run_id": key,
                "started_at": started,
                "revision": rev,
                "verdict": verdict,
                "matched": bool(matched),
            }
            for key, started, rev, verdict, matched in rows
        ]


def get_run(id, run_id):
    with closing(get_connection()) as c:
        row = c.execute(
            "SELECT report FROM scenario_runs WHERE scenario_id=? AND run_id=?",
            (id, run_id),
        ).fetchone()
    return json.loads(row[0]) if row else None


def baseline(id):
    with closing(get_connection()) as c:
        row = c.execute(
            "SELECT report FROM scenario_baselines JOIN scenario_runs USING(scenario_id,run_id) "
            "WHERE scenario_id=?",
            (id,),
        ).fetchone()
    return json.loads(row[0]) if row else None


def change_baseline(id, run_id, previous):
    """Compare and swap so a stale tab cannot replace another reviewer's choice."""
    with closing(get_connection()) as c, c:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute(
            "SELECT run_id FROM scenario_baselines WHERE scenario_id=?", (id,)
        ).fetchone()
        current = row[0] if row else None
        if current != previous:
            raise ValueError(
                "Baseline changed. Reopen run history before trying again."
            )
        if run_id is None:
            c.execute("DELETE FROM scenario_baselines WHERE scenario_id=?", (id,))
            return None
        row = c.execute(
            "SELECT report FROM scenario_runs WHERE scenario_id=? AND run_id=?",
            (id, run_id),
        ).fetchone()
        if not row:
            raise LookupError("Unknown run")
        report = json.loads(row[0])
        if report["verdict"] != "pass" or not report["matched"]:
            raise ValueError(
                "Only passing runs that match every expectation can be baselines."
            )
        c.execute(
            "INSERT INTO scenario_baselines(scenario_id,run_id) VALUES(?,?) "
            "ON CONFLICT(scenario_id) DO UPDATE SET run_id=excluded.run_id",
            (id, run_id),
        )
        return report
