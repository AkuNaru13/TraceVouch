import json
import os
import re
import sqlite3
from contextlib import closing
from contextvars import ContextVar
from hashlib import sha256
from pathlib import Path

from src.sdk.tracevouch_sdk.redaction import redact_rules, sensitive

from .assertions import _masked, lookup, protected_operand, target_step
from .models import MASK, Trace, redact_secrets

DATA = Path(__file__).resolve().parents[2] / "data"
DB = Path(os.getenv("TRACEVOUCH_DB", DATA / "tracevouch.db"))
owner: ContextVar[str | None] = ContextVar("owner", default=None)


def workspace_path(uid):
    return DB.with_name(f"{DB.stem}-{uid}.db")


def get_connection(*, shared=False):
    DB.parent.mkdir(exist_ok=True, parents=True)
    uid = owner.get()
    con = sqlite3.connect(DB if shared or not uid else workspace_path(uid))
    con.executescript("""
 PRAGMA foreign_keys=ON;
 CREATE TABLE IF NOT EXISTS listing_clock(singleton INTEGER PRIMARY KEY, last_seq INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS usage_budgets(agent TEXT PRIMARY KEY, cents INTEGER NOT NULL, warning INTEGER NOT NULL);
 CREATE TABLE IF NOT EXISTS scenarios(id TEXT PRIMARY KEY,name_key TEXT UNIQUE NOT NULL,payload JSON NOT NULL);
 CREATE TABLE IF NOT EXISTS scenario_runs(
   run_id TEXT PRIMARY KEY, scenario_id TEXT NOT NULL REFERENCES scenarios(id) ON DELETE CASCADE,
   started_at TEXT NOT NULL, report JSON NOT NULL);
 CREATE INDEX IF NOT EXISTS scenario_runs_by_time ON scenario_runs(scenario_id,started_at DESC);
 CREATE TABLE IF NOT EXISTS scenario_baselines(
   scenario_id TEXT PRIMARY KEY REFERENCES scenarios(id) ON DELETE CASCADE,
   run_id TEXT NOT NULL REFERENCES scenario_runs(run_id) ON DELETE CASCADE);
 CREATE TABLE IF NOT EXISTS scenario_history(
   scenario_id TEXT NOT NULL REFERENCES scenarios(id) ON DELETE CASCADE,
   revision INTEGER NOT NULL, payload JSON NOT NULL,
   PRIMARY KEY(scenario_id,revision));
 CREATE TRIGGER IF NOT EXISTS archive_scenario BEFORE UPDATE OF payload ON scenarios
 WHEN OLD.payload <> NEW.payload
 BEGIN
   INSERT INTO scenario_history(scenario_id,revision,payload)
   SELECT OLD.id,coalesce(max(revision),0)+1,OLD.payload
   FROM scenario_history WHERE scenario_id=OLD.id;
 END;
 CREATE VIEW IF NOT EXISTS current_scenarios AS
 SELECT rowid AS seq,id,payload,
  1+coalesce((SELECT max(revision) FROM scenario_history WHERE scenario_id=scenarios.id),0) AS revision
 FROM scenarios;
 CREATE VIEW IF NOT EXISTS scenario_versions AS
 SELECT scenario_id,revision,payload FROM scenario_history
 UNION ALL
 SELECT id,1+coalesce((SELECT max(revision) FROM scenario_history WHERE scenario_id=scenarios.id),0),payload
 FROM scenarios;
 CREATE TABLE IF NOT EXISTS traces(id TEXT PRIMARY KEY,payload JSON NOT NULL);
 CREATE INDEX IF NOT EXISTS traces_month ON traces(substr(json_extract(payload,'$.metadata.saved_at'),1,7));
 CREATE TABLE IF NOT EXISTS otlp_runs(trace_id TEXT PRIMARY KEY REFERENCES traces(id) ON DELETE CASCADE,events JSON NOT NULL);
 CREATE TABLE IF NOT EXISTS steps(trace_id TEXT REFERENCES traces(id) ON DELETE CASCADE,position INTEGER,payload JSON NOT NULL,PRIMARY KEY(trace_id,position));
 CREATE TABLE IF NOT EXISTS trace_results(id INTEGER PRIMARY KEY,trace_id TEXT REFERENCES traces(id) ON DELETE CASCADE,payload JSON NOT NULL);
 CREATE INDEX IF NOT EXISTS trace_results_latest ON trace_results(trace_id,id DESC);
 """)
    try:
        _ensure_verdicts(con)
    except Exception:
        con.close()
        raise
    return con


def _ensure_verdicts(db):
    # Backfill only the latest result per trace, once per workspace.
    if db.execute("PRAGMA user_version").fetchone()[0] >= 3:
        return
    with db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("PRAGMA user_version").fetchone()[0] >= 3:
            return
        db.execute("""CREATE TABLE IF NOT EXISTS trace_verdicts(
            trace_id TEXT PRIMARY KEY REFERENCES traces(id) ON DELETE CASCADE,
            result_id INTEGER UNIQUE REFERENCES trace_results(id) ON DELETE CASCADE,
            verdict TEXT NOT NULL)""")
        db.execute(
            "CREATE INDEX IF NOT EXISTS verdict_lookup ON trace_verdicts(verdict,trace_id)"
        )
        for key, rid, payload in db.execute("""
            SELECT trace_id,id,payload FROM trace_results
            WHERE id IN (SELECT max(id) FROM trace_results GROUP BY trace_id)
        """):
            trace = _get(db, key)
            if trace is not None:
                _store_verdict(db, trace, rid, payload)
        db.execute("PRAGMA user_version=3")


def _store_verdict(db, trace, result_id, payload):
    result = _safe_result(payload, trace.model_dump())
    db.execute(
        "INSERT OR REPLACE INTO trace_verdicts VALUES(?,?,?)",
        (trace.id, result_id, result["verdict"] if result else "unscored"),
    )


def next_position(db):
    # SQLite reuses deleted rowids. Allocate in the same transaction as the
    # insert and start above existing rows, including pre-upgrade databases.
    return db.execute("""
        INSERT INTO listing_clock VALUES(1, 1 + max(
            coalesce((SELECT max(rowid) FROM traces), 0),
            coalesce((SELECT max(rowid) FROM scenarios), 0)))
        ON CONFLICT(singleton) DO UPDATE SET last_seq=max(last_seq+1,excluded.last_seq)
        RETURNING last_seq
    """).fetchone()[0]


def write_trace(c, trace: Trace, *, replace=False) -> Trace:
    clean = Trace.model_validate(redact_secrets(trace.model_dump()))
    data = clean.model_dump()
    steps = data.pop("steps")
    if replace:
        c.execute(
            "UPDATE traces SET payload=? WHERE id=?", (json.dumps(data), clean.id)
        )
        c.execute("DELETE FROM steps WHERE trace_id=?", (clean.id,))
        c.execute("DELETE FROM trace_results WHERE trace_id=?", (clean.id,))
    else:
        c.execute(
            "INSERT INTO traces(rowid,id,payload) VALUES(?,?,?)",
            (next_position(c), clean.id, json.dumps(data)),
        )
    c.executemany(
        "INSERT INTO steps VALUES(?,?,?)",
        ((clean.id, i, json.dumps(s)) for i, s in enumerate(steps)),
    )
    return clean


def save_trace(trace: Trace) -> Trace:
    with closing(get_connection()) as c, c:
        return write_trace(c, trace)


def read(c, row):
    data = json.loads(row[0])
    data["steps"] = [
        json.loads(x[0])
        for x in c.execute(
            "SELECT payload FROM steps WHERE trace_id=? ORDER BY position",
            (data["id"],),
        )
    ]
    return Trace.model_validate(redact_secrets(data))


def trace_revision(trace: Trace) -> str:
    return sha256(trace.model_dump_json().encode()).hexdigest()


def _get(c, trace_id):
    row = c.execute("SELECT payload FROM traces WHERE id=?", (trace_id,)).fetchone()
    return read(c, row) if row else None


def get_trace(trace_id: str) -> Trace | None:
    with closing(get_connection()) as c:
        c.execute("BEGIN")
        return _get(c, trace_id)


def trace_pair(first, second):
    with closing(get_connection()) as c:
        c.execute("BEGIN")
        return _get(c, first), _get(c, second)


def _safe_result(payload, trace):
    # Old assertions can repeat a newly protected scalar under neutral keys
    # such as "actual". Do not present a verdict derived from hidden data.
    result = json.loads(payload)
    if redact_secrets(result) != result:
        return None
    for finding in result.get("results", []):
        rule = finding.get("rule", {})
        if redact_rules([rule])[0] != rule:
            return None
        paths = (
            rule.get("path"),
            rule.get("field"),
            finding.get("evidence", {}).get("path"),
        )
        values = (
            finding.get("actual"),
            finding.get("expected"),
            rule.get("value"),
            rule.get("expected"),
        )
        if not any(v not in (None, MASK) for v in values):
            continue
        if any(map(sensitive, paths)):
            return None
        # An older result can echo a header value under a neutral scalar path.
        path = paths[0] or paths[1] or paths[2]
        if isinstance(path, str):
            source = target_step(trace, rule) if "step_id" in rule else trace
            current = lookup(source, path)
            if _masked(current) and finding.get("actual") != current:
                return None
            op = rule.get("op", rule.get("operator"))
            if protected_operand(current, op, finding.get("expected")) and (
                any(v not in (None, MASK) for v in values[1:])
                or (op != "missing" and finding.get("status") != "unknown")
            ):
                return None
    return result


def annotate_actions(result, steps):
    # Resolve wildcard evidence against the same snapshot, including old results.
    for finding in (result or {}).get("results", []):
        rule = finding.get("rule", {})
        if rule.get("op", rule.get("operator")) == "forbidden_action":
            finding["evidence"]["step_numbers"] = [
                i
                for i, step in enumerate(steps, 1)
                if finding["status"] == "fail" and step["action"] == finding["expected"]
            ]


def _scored(trace, with_revision, result):
    data = trace.model_dump()
    data["result"] = _safe_result(result, data) if result else None
    annotate_actions(data["result"], data["steps"])
    if with_revision:
        data["trace_revision"] = trace_revision(trace)
    return data


def scored_trace(trace_id, with_revision=False):
    with closing(get_connection()) as c:
        c.execute("BEGIN")
        trace = _get(c, trace_id)
        if trace is None:
            return None
        row = c.execute(
            "SELECT payload FROM trace_results WHERE trace_id=? ORDER BY id DESC LIMIT 1",
            (trace_id,),
        ).fetchone()
        return _scored(trace, with_revision, row[0] if row else None)


def page_result(rows, items, limit):
    more = len(rows) > limit
    return {
        "items": items,
        "has_more": more,
        "next_cursor": str(rows[limit - 1][0]) if more else None,
    }


def scored_traces(limit=-1, offset=0, with_revision=False, cursor=None):
    ceiling = cursor - 1 if cursor else 2**63 - 1
    size = limit + 1 if cursor is not None else limit
    with closing(get_connection()) as c:
        c.execute("BEGIN")
        rows = c.execute(
            """
            SELECT t.rowid,t.payload, (SELECT payload FROM trace_results WHERE trace_id=t.id ORDER BY id DESC LIMIT 1)
            FROM traces t WHERE t.rowid<=? ORDER BY t.rowid DESC LIMIT ? OFFSET ?
        """,
            (ceiling, size, offset),
        ).fetchall()
        steps = {}
        for key, payload in c.execute(
            """
            SELECT trace_id,payload FROM steps WHERE trace_id IN
            (SELECT id FROM traces WHERE rowid<=? ORDER BY rowid DESC LIMIT ? OFFSET ?)
            ORDER BY trace_id,position
        """,
            (ceiling, limit, offset),
        ):
            steps.setdefault(key, []).append(json.loads(payload))
        results = []
        for _, payload, result in rows if cursor is None else rows[:limit]:
            data = json.loads(payload)
            data["steps"] = steps.get(data["id"], [])
            results.append(
                _scored(
                    Trace.model_validate(redact_secrets(data)), with_revision, result
                )
            )
        return results if cursor is None else page_result(rows, results, limit)


def dashboard(limit, offset, query, version, verdict, cursor=None):
    """Return only labels and counts. Evidence stays on the detail endpoint."""
    with closing(get_connection()) as db:
        db.create_function("fold", 1, lambda v: str(v).casefold())
        db.create_function(
            "agent_version",
            1,
            lambda v: (
                v
                if isinstance(v, str)
                and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._+-]{0,63}", v)
                else ""
            ),
        )
        db.execute("BEGIN")
        ceiling, before = map(int, cursor.split(".")) if cursor else (None, None)
        before = before or None
        groups = db.execute(
            """
            SELECT agent_version(json_extract(payload,'$.metadata.agent_version')),max(rowid)
            FROM traces WHERE :ceiling IS NULL OR rowid <= :ceiling GROUP BY 1 ORDER BY 1
        """,
            {"ceiling": ceiling},
        ).fetchall()
        versions = [v for v, _ in groups]
        if ceiling is None:
            ceiling = max((seq for _, seq in groups), default=0)
        params = {
            "q": query.strip().casefold(),
            "version": version,
            "verdict": verdict,
            "ceiling": ceiling,
            "before": before,
            "limit": limit + 1,
            "offset": offset,
        }
        db.execute("""CREATE TEMP VIEW matches AS
                SELECT t.rowid AS seq,t.id,json_extract(t.payload,'$.name') AS name,
                agent_version(json_extract(t.payload,'$.metadata.agent_version')) AS version,
                json_extract(t.payload,'$.metadata.saved_at') AS saved,
                coalesce(v.verdict,'unscored') AS verdict
                FROM traces t LEFT JOIN trace_verdicts v ON v.trace_id=t.id
        """)
        counts = dict.fromkeys(("pass", "fail", "unknown", "unscored"), 0)
        counts.update(
            db.execute(
                """SELECT verdict,count(*) FROM matches WHERE seq<=:ceiling AND (:version='*' OR version=:version)
            AND (:q='' OR instr(fold(id),:q) OR instr(fold(name),:q)) GROUP BY verdict""",
                params,
            )
        )
        page = db.execute(
            """
            SELECT seq,id,name,version,saved,verdict,(SELECT count(*) FROM steps WHERE trace_id=matches.id),
                   (SELECT json_extract(payload,'$.agent_name') FROM steps
                    WHERE trace_id=matches.id AND position=0)
            FROM matches WHERE seq<=:ceiling AND (:version='*' OR version=:version)
            AND (:q='' OR instr(fold(id),:q) OR instr(fold(name),:q)) AND (:verdict='' OR verdict=:verdict) AND (:before IS NULL OR seq<:before) ORDER BY seq DESC LIMIT :limit OFFSET :offset
        """,
            params,
        )
        rows = page.fetchall()
        next_cursor = f"{ceiling}.{rows[limit - 1][0]}" if len(rows) > limit else None
        items = [
            {
                "id": key,
                "name": redact_secrets(name),
                "metadata": {"agent_version": v, "saved_at": saved},
                "step_count": size,
                "agent_name": redact_secrets(agent),
                "result": None if status == "unscored" else {"verdict": status},
            }
            for _, key, name, v, saved, status, size, agent in rows[:limit]
        ]
        return {
            "items": items,
            "counts": counts,
            "versions": versions,
            "next_cursor": next_cursor,
            "snapshot": str(ceiling),
        }


def save_result(trace_id: str, result: dict, *, revision: str) -> bool:
    # Evaluate without holding a write lock, then verify the exact evidence
    # under the same SQLite writer lock used for OTLP replacement.
    payload = json.dumps(redact_secrets(result))
    with closing(get_connection()) as c, c:
        c.execute("BEGIN IMMEDIATE")
        current = _get(c, trace_id)
        if current is None or trace_revision(current) != revision:
            return False
        inserted = c.execute(
            "INSERT INTO trace_results(trace_id,payload) VALUES(?,?)",
            (trace_id, payload),
        )
        _store_verdict(c, current, inserted.lastrowid, payload)
        return True
