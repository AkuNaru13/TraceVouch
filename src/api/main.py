# SPDX-License-Identifier: MIT
# Copyright (c) 2026 AkuNaru13

import json
import logging
from contextlib import closing
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from sqlite3 import IntegrityError
from typing import Annotated, Any
from uuid import uuid4

from fastapi import APIRouter, Body, Depends, FastAPI, HTTPException, Query, Request
from fastapi import Path as FastPath
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import MutableHeaders
from starlette.middleware.trustedhost import TrustedHostMiddleware

from src.api import auth
from src.sdk.tracevouch_sdk.csv_import import parse_csv
from src.tracevouch import __version__, demo_agent, editor, otlp, storage, usage
from src.tracevouch.assertions import evaluate, target_step
from src.tracevouch.auth import verify_api_key
from src.tracevouch.editor import Scenario
from src.tracevouch.execution import TraceTooLargeError, execute_trace
from src.tracevouch.models import Trace, redact_secrets
from src.tracevouch.replay import compare_with_baseline, replay_trace
from src.tracevouch.scenario import ScenarioMismatchError, run_scenario

app = FastAPI(
    title="TraceVouch",
    version=__version__,
    openapi_url=None,
    docs_url=None,
    redoc_url=None,
)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
)


SECURITY_HEADERS = {
    "Cache-Control": "no-cache, no-store",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "connect-src 'self'; font-src 'self'; object-src 'none'; "
        "base-uri 'self'; form-action 'self'; frame-ancestors 'none'; report-uri /csp-report;"
    ),
}


@app.exception_handler(Exception)
async def server_error(request, exc):
    # Starlette generates unhandled errors outside application middleware.
    return JSONResponse(
        {"detail": "Internal server error"}, 500, headers=SECURITY_HEADERS
    )


class Guard:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        downstream = send

        async def send(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.update(SECURITY_HEADERS)
            await downstream(message)

        async def forward(request):
            await self.app(scope, request.receive, send)

        response = await guard(Request(scope, receive), forward)
        if response is not None:
            await response(scope, receive, send)


app.add_middleware(Guard)
app.add_middleware(GZipMiddleware, minimum_size=256)


async def guard(request: Request, call_next):
    if request.headers.get("origin") not in (
        None,
        "http://127.0.0.1:5173",
        "http://127.0.0.1:8000",
        "http://localhost:5173",
        "http://localhost:8000",
    ):
        return JSONResponse({"detail": "Origin denied"}, 403)
    if request.method in ("POST", "PUT"):
        report = request.url.path == "/csp-report"
        limit = 16384 if report else 1048576
        body = bytearray()
        async for part in request.stream():
            if len(body) + len(part) > limit:
                return JSONResponse({"detail": "Payload too large"}, 413)
            body.extend(part)
        mime = request.headers.get("content-type", "").split(";")[0]
        if (
            body
            and mime != "application/json"
            and not (request.url.path == "/v1/traces" and mime == otlp.PROTO)
            and not (report and mime == "application/csp-report")
        ):
            return JSONResponse({"detail": "Expected JSON"}, 415)

        async def receive():
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        request = Request(request.scope, receive)
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse({"detail": "Invalid request"}, 422)


def report_logger(path: Path):
    logger = logging.getLogger(f"tracevouch.csp.{path.resolve()}")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    if logger.handlers:
        return logger
    handler = RotatingFileHandler(
        path, maxBytes=262144, backupCount=3, delay=True, encoding="utf8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    logger.addHandler(handler)
    return logger


report_path = Path("logs/csp.log")
reports = report_logger(report_path)


@app.post("/csp-report", status_code=204, include_in_schema=False)
async def csp_report(request: Request):
    try:
        body = await request.json()
    except (ValueError, RecursionError):
        raise HTTPException(400, "Invalid CSP report") from None
    report = body.get("csp-report") if isinstance(body, dict) else None
    if not isinstance(report, dict):
        raise HTTPException(400, "Invalid CSP report")
    # Never retain request URLs, script samples, policy nonces or client identifiers.
    directive = report.get("effective-directive") or report.get("violated-directive")
    if directive not in (
        "script-src",
        "script-src-elem",
        "script-src-attr",
        "style-src",
        "connect-src",
        "img-src",
        "font-src",
        "frame-ancestors",
        "object-src",
        "base-uri",
        "form-action",
        "default-src",
    ):
        directive = "other"
    blocked = report.get("blocked-uri")
    if blocked not in ("inline", "eval", "data", "blob"):
        blocked = "other"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    reports.info(json.dumps({"directive": directive, "blocked": blocked}))
    return Response(status_code=204)


@app.head("/health", include_in_schema=False)
@app.get("/health")
def health():
    return {"ok": True}


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


protected = APIRouter(
    dependencies=[
        Depends(verify_api_key),
        Depends(auth.workspace),
        Depends(auth.workload),
    ]
)


@protected.get("/openapi.json", include_in_schema=False)
def schema():
    return app.openapi()


for action in (auth.register, auth.login):
    protected.add_api_route(
        "/auth/" + action.__name__,
        action,
        methods=["POST"],
        dependencies=[Depends(auth.throttle)],
    )
protected.add_api_route("/auth/logout", auth.logout, methods=["POST"], status_code=204)


@protected.post("/auth/delete", status_code=204, dependencies=[Depends(auth.throttle)])
def delete_account(
    body: auth.Erasure, user: Annotated[auth.User, Depends(auth.get_current_user)]
):
    auth.erase_account(body, user)


@protected.get("/auth/me")
@protected.get("/dashboard")
def me(user: Annotated[auth.User, Depends(auth.get_current_user)]):
    return user


private = [Depends(auth.get_current_user)]


@protected.post("/v1/traces", dependencies=private, response_class=Response)
async def export_traces(request: Request):
    media = request.headers.get("content-type", "").split(";")[0].strip()
    encoding = request.headers.get("content-encoding", "identity").lower()
    if media not in ("application/json", otlp.PROTO) or encoding not in (
        "identity",
        "gzip",
    ):
        raise HTTPException(415, "Expected OTLP JSON or Protobuf with optional gzip")
    try:
        export = await run_in_threadpool(
            otlp.decode, await request.body(), media == otlp.PROTO, encoding == "gzip"
        )
        await run_in_threadpool(otlp.ingest, export)
    except OverflowError:
        raise HTTPException(413, "OTLP export exceeds size or span limit")
    except (ValueError, IntegrityError):
        raise HTTPException(400, "Invalid or conflicting OTLP trace export")
    return Response(content=b"" if media == otlp.PROTO else b"{}", media_type=media)


@protected.get("/usage", dependencies=private)
def usage_summary():
    return usage.summary()


@protected.put("/usage/budget", dependencies=private)
def configure_budget(budget: usage.Budget):
    usage.configure(budget)
    return usage.summary()


@protected.get("/dashboard/traces", dependencies=private)
def dashboard(
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
    q: Annotated[str, Query(max_length=512)] = "",
    version: str = "*",
    verdict: str = "",
    cursor: Annotated[str | None, Query(pattern=r"^[0-9]{1,18}\.[0-9]{1,18}$")] = None,
):
    if cursor and offset:
        raise HTTPException(422, "Use cursor or offset, not both")
    return storage.dashboard(limit, offset, q, version, verdict, cursor)


ListingCursor = Annotated[int | None, Query(ge=0, le=2**63 - 1)]


def listing(reader, limit, offset, with_revision, cursor):
    if cursor and offset:
        raise HTTPException(422, "Offset is only valid on the first page")
    return reader(limit, offset, with_revision, cursor)


@protected.get("/traces/my", dependencies=private)
def mine(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0, le=2147483647),
    with_revision: bool = False,
    cursor: ListingCursor = 0,
):
    return listing(storage.scored_traces, limit, offset, with_revision, cursor)


@protected.get("/scenarios/my", dependencies=private)
def my_scenarios(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0, le=2147483647),
    cursor: ListingCursor = 0,
):
    return listing(editor.list_all, limit, offset, False, cursor)


@protected.get("/traces/{id}/visualize", dependencies=private)
@protected.post("/traces/{id}/visualize", dependencies=private)
def visualize(id: str, include_trace: bool = False):
    trace = get(id)
    steps = trace["steps"]
    findings = (trace["result"] or {}).get("results", [])
    positions = []

    by_step = {}
    for index, finding in enumerate(findings):
        evidence = finding["evidence"]
        if "step_numbers" in evidence:
            for number in evidence["step_numbers"]:
                by_step.setdefault(steps[number - 1]["id"], []).append(index)
            continue
        target = target_step(trace, finding.get("rule") or finding["evidence"])
        if isinstance(target, dict):
            by_step.setdefault(target["id"], []).append(index)
    for i, step in enumerate(steps):
        indices = by_step.get(step["id"], [])
        statuses = [findings[j]["status"] for j in indices]
        verdict = (
            "fail"
            if step["error"] or "fail" in statuses
            else "pass"
            if statuses and all(x == "pass" for x in statuses)
            else "unknown"
        )
        positions.append({"id": step["id"], "z": i, "verdict": verdict})
        if include_trace:
            positions[-1]["finding_indices"] = indices
    return {"positions": positions, **({"trace": trace} if include_trace else {})}


def load(id):
    t = storage.get_trace(id)
    if t is None:
        raise HTTPException(404, "Unknown trace")
    return t.model_dump()


def inspect_trace(payload):
    if not isinstance(payload, dict) or payload.get("allow_empty"):
        raise ValueError("Expected a trace object with at least one step")
    trace = Trace.model_validate(redact_secrets(payload))
    if not trace.name.strip() or len(trace.name) > 256 or len(trace.steps) > 10000:
        raise ValueError("Use a trace name of 1–256 characters and at most 10000 steps")
    if any(len(step.agent_name) > 256 for step in trace.steps):
        raise ValueError("Agent names must be at most 256 characters")
    list(usage.calls(trace.metadata))
    execute_trace(trace)
    return trace


@protected.post("/traces/validate")
def validate_trace(payload: Annotated[Any, Body()] = None, csv: bool = False):
    errors = []
    extra = {}
    preview = {}
    try:
        if csv:
            if not isinstance(payload, dict) or not isinstance(
                payload.get("csv_text"), str
            ):
                raise ValueError("Expected csv_text")
            summary, steps, verdicts = parse_csv(payload["csv_text"])
            errors.extend(summary["errors"])
            extra["counts"] = {k: summary[k] for k in ("rows", "valid", "invalid")}
            payload = {
                "id": uuid4().hex,
                "name": "CSV import " + uuid4().hex[:8],
                "steps": steps,
                "final_response": None,
                "metadata": {"expected_verdicts": verdicts},
            }
            if not steps:
                return {"valid": False, "redacted": {}, "errors": errors, **extra}
        trace = inspect_trace(payload)
        preview = trace.model_dump()
        # Validation is not execution history. Do not synthesize capture times.
        preview["metadata"] = redact_secrets(payload.get("metadata", {}))
    except ValidationError as exc:
        errors.extend(validation_errors(exc))
    except RecursionError:
        errors.append("Trace nesting exceeds the supported limit")
    except ValueError as exc:
        errors.append(str(exc))
    return {"valid": not errors, "redacted": preview, "errors": errors, **extra}


@protected.post("/traces", status_code=201)
def upload(trace: dict):
    try:
        t = inspect_trace(trace)
        t.metadata["saved_at"] = datetime.now(timezone.utc).isoformat()
        return {"id": storage.save_trace(t).id}
    except IntegrityError:
        raise HTTPException(409, "Duplicate ID")
    except TraceTooLargeError as exc:
        raise HTTPException(422, str(exc)) from exc
    except (ValueError, RecursionError):
        raise HTTPException(422, "Invalid trace or size limit exceeded")


@protected.get("/traces")
def traces(
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
    cursor: ListingCursor = None,
):
    return listing(storage.scored_traces, limit, offset, False, cursor)


@protected.get("/traces/by-id/{id}")
@protected.get("/traces/{id}")
def get(id: str, with_revision: bool = False):
    trace = storage.scored_trace(id, with_revision)
    if trace is None:
        raise HTTPException(404, "Unknown trace")
    return trace


@protected.delete("/traces/{id}", status_code=204, dependencies=private)
def delete_trace(id: str, revision: Annotated[str, Query(min_length=1)]):
    with closing(storage.get_connection()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        trace = storage._get(db, id)
        if trace is None:
            raise HTTPException(404, "Unknown trace")
        if revision != storage.trace_revision(trace):
            raise HTTPException(409, "Trace changed. Reload before deleting.")
        db.execute("DELETE FROM traces WHERE id=?", (id,))


@protected.post("/traces/{id}/assert")
def check(id: str, body: dict | list[dict]):
    trace = storage.get_trace(id)
    if trace is None:
        raise HTTPException(404, "Unknown trace")
    revision = storage.trace_revision(trace)
    conflict = (
        "The trace changed. Reload it and review the steps before rerunning checks."
    )
    if isinstance(body, dict) and body.get("trace_revision", revision) != revision:
        raise HTTPException(409, conflict)
    rules = body.get("rules") if isinstance(body, dict) else body
    if (
        not isinstance(rules, list)
        or not 1 <= len(rules) <= 32
        or not all(isinstance(r, dict) for r in rules)
    ):
        raise HTTPException(422, "Invalid rules")
    if any(len(str(r.get("path", r.get("field", "")))) > 1024 for r in rules):
        raise HTTPException(422, "Rule path exceeds 1024 characters")
    snapshot = trace.model_dump()
    result = evaluate(snapshot, rules)
    storage.annotate_actions(result, snapshot["steps"])
    if not storage.save_result(id, result, revision=revision):
        raise HTTPException(409, conflict)
    return result


@protected.get("/traces/{baseline_id}/compare/{candidate_id}")
def compare_traces(baseline_id: str, candidate_id: str):
    if baseline_id == candidate_id:
        raise HTTPException(422, "Choose two different recordings")
    first, second = storage.trace_pair(baseline_id, candidate_id)
    if first is None or second is None:
        raise HTTPException(404, "Unknown trace")
    baseline, candidate = first.model_dump(), second.model_dump()
    return {
        "baseline_revision": storage.trace_revision(first),
        "candidate_revision": storage.trace_revision(second),
        "baseline": baseline,
        "candidate": candidate,
        "comparison": compare_with_baseline(candidate, baseline),
    }


@protected.post("/traces/{id}/replay")
def replay(id: str):
    return replay_trace(load(id))


@app.exception_handler(editor.RevisionConflict)
async def revision_conflict(request, exc):
    return JSONResponse(
        {
            "detail": "Scenario changed. Export any unsaved edits, then reload and review the latest revision."
        },
        409,
    )


ExpectedRevision = Annotated[int | None, Query(ge=1, le=2147483647)]


@protected.get("/scenarios")
def scenarios(
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
    with_revision: bool = False,
    cursor: ListingCursor = None,
):
    return listing(editor.list_all, limit, offset, with_revision, cursor)


@protected.get("/scenarios/{id}")
def get_scenario(id: str) -> Scenario:
    item = editor.get(id)
    if item is None:
        raise HTTPException(404, "Unknown scenario")
    return item


@protected.get("/scenarios/{id}/baseline")
def scenario_baseline(id: str):
    if editor.get(id) is None:
        raise HTTPException(404, "Unknown scenario")
    return editor.baseline(id)


@protected.put("/scenarios/{id}/baseline")
def set_scenario_baseline(
    id: str,
    run_id: Annotated[str, Body(embed=True, min_length=1)],
    previous: Annotated[str | None, Body(embed=True)] = None,
):
    try:
        return editor.change_baseline(id, run_id, previous)
    except LookupError:
        raise HTTPException(404, "Unknown run") from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@protected.delete("/scenarios/{id}/baseline", status_code=204)
def clear_scenario_baseline(id: str, run_id: str):
    try:
        editor.change_baseline(id, None, run_id)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None


@protected.get("/scenarios/{id}/runs")
def scenario_runs(
    id: str,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
):
    rows = editor.run_history(id, limit, offset)
    if not rows and editor.get(id) is None:
        raise HTTPException(404, "Unknown scenario")
    return rows


@protected.get("/scenarios/{id}/runs/{run_id}")
def scenario_run(id: str, run_id: str):
    report = editor.get_run(id, run_id)
    if report is None:
        raise HTTPException(404, "Unknown run")
    return report


@protected.get("/scenarios/{id}/revisions")
def scenario_revisions(
    id: str,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=2147483647)] = 0,
):
    rows = editor.revisions(id, limit, offset)
    if not rows and not editor.get(id):
        raise HTTPException(404, "Unknown scenario")
    return rows


Revision = Annotated[int, FastPath(ge=1, le=2147483647)]


@protected.get("/scenarios/{id}/revisions/{revision}")
def scenario_revision(id: str, revision: Revision):
    version = editor.snapshot(id, revision)
    if not version:
        raise HTTPException(404, "Unknown scenario revision")
    return version


@protected.post("/scenarios/{id}/revisions/{revision}/run")
def run_revision(id: str, revision: Revision):
    result = editor.run(id, revision)
    if not result:
        raise HTTPException(404, "Unknown scenario revision")
    return result


def validation_errors(exc: ValidationError):
    return [
        ".".join(map(str, e["loc"])) + ": " + e["msg"]
        for e in exc.errors(include_input=False)
    ]


@protected.post("/scenarios/validate")
def validate_scenario(payload: Annotated[Any, Body()] = None):
    try:
        Scenario.model_validate(payload)
    except ValidationError as exc:
        return {"valid": False, "errors": validation_errors(exc)}
    return {"valid": True, "errors": []}


@protected.post("/scenarios/import")
def import_scenarios(payload: Annotated[list[Any], Body(max_length=500)]):
    created, errors = [], []
    skipped = 0
    for index, record in enumerate(payload, 1):
        try:
            item = Scenario.model_validate(record)
            created.append(editor.save(item, create=True))
        except ValidationError as exc:
            errors.extend(f"Item {index} · {msg}" for msg in validation_errors(exc))
        except IntegrityError:
            skipped += 1
    return {"created": created, "skipped": skipped, "errors": errors}


@protected.post("/scenarios/run")
def run_scenarios(
    ids: Annotated[list[str], Body(embed=True, max_length=500)],
    revisions: Annotated[dict[str, int] | None, Body()] = None,
):
    if revisions is not None and set(revisions) != set(ids):
        raise HTTPException(422, "Supply a revision for each selected scenario")
    results = editor.run_batch(ids, revisions)
    if results is None:
        raise HTTPException(404, "Unknown scenario")
    return {"results": results}


def persist(item, create, expected_revision=None):
    try:
        saved = editor.save(item, create=create, expected_revision=expected_revision)
    except IntegrityError:
        raise HTTPException(409, "Scenario name already exists")
    if not saved:
        raise HTTPException(404, "Unknown scenario")
    return saved


@protected.post("/scenarios", status_code=201)
def create_scenario(item: Scenario) -> Scenario:
    return persist(item, True)


@protected.put("/scenarios/{id}")
def update_scenario(
    id: str, item: Scenario, expected_revision: ExpectedRevision = None
):
    if "id" in item.model_fields_set and item.id != id:
        raise HTTPException(422, "Scenario ID mismatch")
    item.id = id
    return persist(item, False, expected_revision)


@protected.delete("/scenarios/{id}", status_code=204)
def delete_scenario(id: str, expected_revision: ExpectedRevision = None):
    if not editor.remove(id, expected_revision):
        raise HTTPException(404, "Unknown scenario")


@protected.post("/scenarios/{id}/run")
def scenario(
    id: str, case: dict | None = None, expected_revision: ExpectedRevision = None
):
    if case is None:
        if id not in demo_agent.AGENTS and id not in demo_agent.LEGACY:
            report = editor.run(id, expected_revision=expected_revision)
            if report is not None:
                return report
            raise HTTPException(404, "Unknown scenario")
        t = demo_agent.run(id)
        t.id = id + "-" + uuid4().hex
        execute_trace(t)
        t.metadata["saved_at"] = datetime.now(timezone.utc).isoformat()
        storage.save_trace(t)
        result = check(t.id, demo_agent.rules(id))
        return {"id": t.id, "verdict": result["verdict"]}
    try:
        if (
            case["id"] != id
            or len(case["steps"]) > 10
            or len(case["expected"]["rules"]) > 10
        ):
            raise ValueError
        return run_scenario(case)
    except ScenarioMismatchError as e:
        return JSONResponse(e.report, 409)
    except (KeyError, TypeError, ValueError, AttributeError):
        raise HTTPException(422, "Invalid scenario")


app.include_router(protected)
