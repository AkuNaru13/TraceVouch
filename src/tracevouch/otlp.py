"""Normalize OTLP trace exports into workspace-local TraceVouch recordings."""

import base64
import gzip
import io
import json
import re
import zlib
from contextlib import closing
from datetime import datetime, timezone

from google.protobuf.json_format import ParseDict, ParseError
from google.protobuf.message import DecodeError
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
    ExportTraceServiceRequest,
)
from opentelemetry.proto.trace.v1.trace_pb2 import Status

from src.sdk.tracevouch_sdk.usage import cost

from . import storage
from .execution import execute_trace
from .models import Trace

PROTO = "application/x-protobuf"
MAX_BODY = 1048576
MAX_SPANS = 1024


def _wire_id(value, size):
    if (
        not isinstance(value, str)
        or not re.fullmatch(r"[a-fA-F0-9]+", value)
        or len(value) != size * 2
    ):
        raise ValueError("Invalid OTLP identifier")
    return base64.b64encode(bytes.fromhex(value)).decode("ascii")


def _json_request(raw):
    data = json.loads(raw)
    if not isinstance(data, dict) or (data and "resourceSpans" not in data):
        raise ValueError("Expected OTLP resourceSpans")
    # OTLP JSON uses hex rather than protobuf JSON's base64 for span identifiers.
    for resource in data.get("resourceSpans", []):
        for scope in resource.get("scopeSpans", []):
            for span in scope.get("spans", []):
                span["traceId"] = _wire_id(span["traceId"], 16)
                span["spanId"] = _wire_id(span["spanId"], 8)
                if span.get("parentSpanId"):
                    span["parentSpanId"] = _wire_id(span["parentSpanId"], 8)
                span.pop("links", None)
                span.pop("events", None)
    return ParseDict(data, ExportTraceServiceRequest(), ignore_unknown_fields=True)


def decode(raw, binary, compressed):
    try:
        if compressed:
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                raw = stream.read(MAX_BODY + 1)
            if len(raw) > MAX_BODY:
                raise OverflowError("Export too large")
        if binary:
            return ExportTraceServiceRequest.FromString(raw)
        return _json_request(raw)
    except (
        DecodeError,
        ParseError,
        KeyError,
        AttributeError,
        TypeError,
        RecursionError,
        EOFError,
        OSError,
        zlib.error,
    ) as exc:
        raise ValueError("Malformed OTLP export") from exc


def _attrs(items):
    result = {}
    for item in items:
        field = item.value.WhichOneof("value")
        if field in ("string_value", "int_value", "double_value"):
            result[item.key] = getattr(item.value, field)
    return result


def _label(value, default):
    if not isinstance(value, str) or not value.strip():
        return default
    # Never store raw URLs, query strings or structured payloads as labels.
    return (
        value
        if re.fullmatch(r"[\w .:/-]{1,128}", value) and "://" not in value
        else default
    )


def _event(span, service):
    if (
        len(span.trace_id) != 16
        or not any(span.trace_id)
        or len(span.span_id) != 8
        or not any(span.span_id)
        or len(span.parent_span_id) not in (0, 8)
        or not span.start_time_unix_nano
        or span.end_time_unix_nano < span.start_time_unix_nano
    ):
        raise ValueError("Invalid span")
    attrs = _attrs(span.attributes)
    operation = attrs.get("gen_ai.operation.name")
    tool = attrs.get("gen_ai.tool.name")
    agent = attrs.get("gen_ai.agent.name")
    kind = (
        "tool"
        if tool or operation == "execute_tool"
        else "agent"
        if (
            operation in ("invoke_agent", "create_agent", "invoke_workflow")
            or (not operation and agent)
        )
        else "model"
        if (
            operation in ("chat", "text_completion", "generate_content", "embeddings")
            or "gen_ai.request.model" in attrs
        )
        else "span"
    )
    default = _label(span.name, kind)
    event = {
        "name": _label(
            tool if kind == "tool" else agent if kind == "agent" else operation, default
        ),
        "kind": kind,
        "service": service,
        "parent": span.parent_span_id.hex() if any(span.parent_span_id) else None,
        "start": span.start_time_unix_nano,
        "end": span.end_time_unix_nano,
        "failed": span.status.code == Status.STATUS_CODE_ERROR,
    }
    if agent:
        event["agent"] = _label(agent, service)
    counts = (
        attrs.get("gen_ai.usage.input_tokens"),
        attrs.get("gen_ai.usage.output_tokens"),
    )
    has_model = "gen_ai.request.model" in attrs or "gen_ai.response.model" in attrs
    if counts != (None, None) or kind == "model" or has_model:
        call = {
            "model": _label(
                attrs.get("gen_ai.response.model") or attrs.get("gen_ai.request.model"),
                "unspecified",
            ),
            "input_count": counts[0],
            "output_count": counts[1],
        }
        for key in ("input_per_million", "output_per_million"):
            if "tracevouch." + key in attrs:
                call[key] = attrs["tracevouch." + key]
        if None in counts:
            call = {k: v for k, v in call.items() if v is not None}
            cost(call, partial=True)
            event["partial_usage"] = True
            event["partial_call"] = call
        else:
            cost(call)
            event["usage"] = call
    return event


def _trace(trace_id, events, saved_at):
    ids = sorted(events, key=lambda sid: (events[sid]["start"], sid))
    origin = events[ids[0]]["start"]
    children = {}
    for sid in ids:
        parent = events[sid]["parent"]
        children.setdefault(parent if parent in events else None, []).append(sid)
    roots = children.get(None, [])
    if not roots:
        raise ValueError("Cyclic parents")
    spans = []
    steps = {}
    stack = [(sid, None, None) for sid in reversed(roots)]
    while stack:
        sid, parent, inherited = stack.pop()
        e = events[sid]
        agent = e.get("agent") or (
            e["name"] if e["kind"] == "agent" else inherited or e["service"]
        )
        duration = (e["end"] - e["start"]) / 1_000_000
        s = {
            "span_id": sid,
            "parent_span_id": parent,
            "name": e["name"],
            "kind": e["kind"],
            "agent_name": agent,
            "start_ms": (e["start"] - origin) / 1_000_000,
            "duration_ms": duration,
            "status": "error" if e["failed"] else "completed",
        }
        if e["parent"] and parent is None:
            s["missing_parent_id"] = e["parent"]
        if "usage" in e:
            s["model_calls"] = [e["usage"]]
        if e.get("partial_usage"):
            s["partial_usage"] = True
            if "partial_call" in e:
                s["partial_calls"] = [e["partial_call"]]
        spans.append(s)
        if e["kind"] != "agent" or sid not in children or e["failed"]:
            s["step_id"] = sid
            steps[sid] = {
                "id": sid,
                "agent_name": agent,
                "action": e["name"],
                "observation": {"completed": not e["failed"], "duration_ms": duration},
                "error": "OTLP error" if e["failed"] else None,
            }
        stack.extend((child, sid, agent) for child in reversed(children.get(sid, [])))
    if len(spans) != len(events):
        raise ValueError("Cyclic parents")
    trace = Trace(
        id=trace_id,
        name=spans[0]["name"],
        steps=[steps[i] for i in ids if i in steps],
        final_response=None,
        metadata={
            "source": "otlp",
            "spans": spans,
            "saved_at": saved_at,
            "started_at": datetime.fromtimestamp(
                origin / 1e9, timezone.utc
            ).isoformat(),
        },
    )
    execute_trace(trace)
    trace.metadata["step_timestamps"] = [
        datetime.fromtimestamp(events[step.id]["start"] / 1e9, timezone.utc).isoformat()
        for step in trace.steps
    ]
    return trace


def ingest(export):
    batches = {}
    count = 0
    for resource in export.resource_spans:
        service = _label(
            _attrs(resource.resource.attributes).get("service.name"), "OpenTelemetry"
        )
        for scope in resource.scope_spans:
            for span in scope.spans:
                count += 1
                if count > MAX_SPANS:
                    raise OverflowError("Too many spans")
                event = _event(span, service)
                batch = batches.setdefault(span.trace_id.hex(), {})
                if batch.setdefault(span.span_id.hex(), event) != event:
                    raise ValueError("Conflicting duplicate span")
    if not batches:
        return
    with closing(storage.get_connection()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        for trace_id, batch in batches.items():
            row = db.execute(
                "SELECT events FROM otlp_runs WHERE trace_id=?", (trace_id,)
            ).fetchone()
            state = (
                json.loads(row[0])
                if row
                else {"events": {}, "saved_at": datetime.now(timezone.utc).isoformat()}
            )
            events = state["events"]
            for key, event in batch.items():
                old = events.get(key)
                if old is None or old == event:
                    continue
                # Older receivers discarded partial measurements. Only enrich
                # when every field that was actually retained still agrees.
                legacy = event.copy()
                if "partial_call" in legacy and "partial_call" not in old:
                    incoming = legacy.pop("partial_call")
                    if "partial_usage" not in old and not {
                        "input_count",
                        "output_count",
                    }.intersection(incoming):
                        legacy.pop("partial_usage")
                if legacy != old:
                    raise ValueError("Conflicting duplicate span")
            if all(events.get(k) == v for k, v in batch.items()):
                continue
            events.update(batch)
            if len(events) > MAX_SPANS:
                raise OverflowError("Too many spans")
            trace = _trace(trace_id, events, state["saved_at"])
            storage.write_trace(db, trace, replace=bool(row))
            db.execute(
                "INSERT OR REPLACE INTO otlp_runs VALUES(?,?)",
                (trace_id, json.dumps(state)),
            )
