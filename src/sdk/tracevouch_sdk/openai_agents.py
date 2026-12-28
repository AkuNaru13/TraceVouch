"""Opt-in processor for the OpenAI Agents SDK. No global registration on import."""

import logging
from threading import Lock

import httpx
from agents.tracing import TracingProcessor

from .recording import _Run
from .usage import rate, record_call

_log = logging.getLogger(__name__)


def _name(value, fallback):
    return value.strip()[:128] if isinstance(value, str) and value.strip() else fallback


def _describe(data):
    if data.type == "agent":
        return "agent", _name(data.name, "Agent")
    if data.type == "function":
        return "tool", _name(data.name, "Tool")
    if data.type in ("generation", "response"):
        return "model", "Model"
    if data.type == "handoff":
        return "span", "Handoff to " + _name(data.to_agent, "agent")[:110]
    return "span", _name(getattr(data, "name", None), data.type)


def _model(data, span, step, rates):
    response = getattr(data, "response", None)
    model = _name(
        getattr(data, "model", None) or getattr(response, "model", None), "Model"
    )
    span["name"] = step["action"] = model
    usage = data.usage or getattr(response, "usage", None)
    if not usage:
        usage = {}
    call = {"model": model}
    for key in ("input", "output"):
        field = key + "_tokens"
        call[key + "_count"] = (
            usage.get(field) if isinstance(usage, dict) else getattr(usage, field, None)
        )
    if model in rates:
        call["input_per_million"], call["output_per_million"] = rates[model]
    record_call(span, call)


class TraceVouchProcessor(TracingProcessor):
    def __init__(self, client, rates=None):
        self.client = client
        self.rates = {}
        for model, (incoming, outgoing) in (rates or {}).items():
            rate(incoming)
            rate(outgoing)
            self.rates[model] = incoming, outgoing
        self._lock = Lock()
        self._runs = {}

    def on_trace_start(self, trace):
        with self._lock:
            if trace.trace_id in self._runs:
                return
            name = _name(trace.name, "Workflow")
            run = _Run(self.client, name)
            run.trace["metadata"]["source"] = "openai_agents"
            root = run.start(None, name, True)
            root[0]["kind"] = "span"
            self._runs[trace.trace_id] = run, root, {}

    def on_span_start(self, span):
        with self._lock:
            state = self._runs.get(span.trace_id)
            if not state:
                return
            run, root, active = state
            if span.span_id in active:
                return
            parent = active.get(span.parent_id, root)
            kind, label = _describe(span.span_data)
            entry = run.start(parent[0], label, kind == "agent")
            entry[0]["kind"] = kind
            if span.parent_id and parent is root:
                entry[0]["missing_parent_id"] = "unavailable"
            active[span.span_id] = entry

    def on_span_end(self, span):
        with self._lock:
            state = self._runs.get(span.trace_id)
            if not state:
                return
            run, _, active = state
            entry = active.pop(span.span_id, None)
            if not entry:
                return
            record, step, _ = entry
            if record["kind"] == "model":
                _model(span.span_data, record, step, self.rates)
            elif span.span_data.type == "handoff":
                record["name"] = step["action"] = _describe(span.span_data)[1]
            run.end(*entry, "SpanError" if span.error else None)

    def on_trace_end(self, trace):
        with self._lock:
            state = self._runs.pop(trace.trace_id, None)
            if not state:
                return
            run, root, _ = state
            payload = run.end(*root, None)
        try:
            self.client.upload_trace(payload)
        except (httpx.HTTPError, ValueError, RuntimeError):
            _log.warning("TraceVouch processor upload failed")

    def force_flush(self):
        """Completed workflows upload synchronously."""

    def shutdown(self):
        with self._lock:
            self._runs.clear()
