"""Opt-in native callbacks. Never serialize callback payloads or exception messages."""

import logging
from threading import Lock

import httpx
from langchain_core.callbacks import BaseCallbackHandler

from .recording import _Run
from .usage import rate, record_call

_log = logging.getLogger(__name__)


def _label(value, fallback):
    return value.strip()[:128] if isinstance(value, str) and value.strip() else fallback


def _usage(response, model, rates):
    # Provider totals cover the whole batch. Otherwise count one message per prompt.
    output = response.llm_output or {}
    totals = output.get("token_usage") or output.get("usage")
    if totals:
        counts = [totals]
    else:
        counts = [
            getattr(getattr(group[0], "message", None), "usage_metadata", None)
            for group in response.generations
            if group
        ]
    for usage in counts or [None]:
        if not isinstance(usage, dict):
            usage = {}
        call = {
            "model": model,
            "input_count": usage.get("input_tokens", usage.get("prompt_tokens")),
            "output_count": usage.get("output_tokens", usage.get("completion_tokens")),
        }
        if model in rates:
            call["input_per_million"], call["output_per_million"] = rates[model]
        yield call


class TraceVouchCallback(BaseCallbackHandler):
    """One upload per top-level invocation, including failed invocations."""

    def __init__(self, client, source="langchain", rates=None):
        self.client = client
        self.source = source
        self.rates = {}
        for model, (incoming, outgoing) in (rates or {}).items():
            rate(incoming)
            rate(outgoing)
            self.rates[model] = incoming, outgoing
        self._lock = Lock()
        self._active = {}

    def _start(
        self,
        kind,
        serialized,
        *,
        run_id,
        parent_run_id=None,
        name=None,
        metadata=None,
        **kwargs,
    ):
        label = _label(name or (serialized or {}).get("name"), kind)
        if kind == "model":
            label = _label((metadata or {}).get("ls_model_name"), label)
        with self._lock:
            if run_id in self._active:
                return
            if parent_run_id is None:
                run = _Run(self.client, label)
                run.trace["metadata"]["source"] = self.source
                parent = None
            else:
                entry = self._active.get(parent_run_id)
                if entry is None:
                    return
                run, parent = entry[:2]
            span, step, start = run.start(parent, label, kind == "agent")
            span["kind"] = kind
            self._active[run_id] = run, span, step, start

    def _finish(self, run_id, error=None, response=None):
        with self._lock:
            entry = self._active.pop(run_id, None)
            if entry is None:
                return
            run, span, step, start = entry
            if response is not None:
                for call in _usage(response, span["name"], self.rates):
                    record_call(span, call)
            trace = run.end(
                span, step, start, type(error).__name__ if error is not None else None
            )
            if trace is None:
                return
            # Cancellation can leave child callbacks pending after the root closes.
            for key, child in list(self._active.items()):
                if child[0] is run:
                    del self._active[key]
        try:
            self.client.upload_trace(trace)
        except (httpx.HTTPError, ValueError, RuntimeError):
            _log.warning("TraceVouch callback upload failed")

    def on_chain_start(self, serialized, inputs, **kwargs):
        self._start("agent", serialized, **kwargs)

    def on_tool_start(self, serialized, input_str, **kwargs):
        self._start("tool", serialized, **kwargs)

    def on_retriever_start(self, serialized, query, **kwargs):
        self._start("tool", serialized, **kwargs)

    def on_llm_start(self, serialized, prompts, **kwargs):
        self._start("model", serialized, **kwargs)

    def on_chat_model_start(self, serialized, messages, **kwargs):
        self._start("model", serialized, **kwargs)

    def on_llm_end(self, response, *, run_id, **kwargs):
        self._finish(run_id, response=response)

    def on_chain_end(self, outputs, *, run_id, **kwargs):
        self._finish(run_id)

    def on_tool_end(self, output, *, run_id, **kwargs):
        self._finish(run_id)

    def on_retriever_end(self, documents, *, run_id, **kwargs):
        self._finish(run_id)

    def on_chain_error(self, error, *, run_id, **kwargs):
        self._finish(run_id, error)

    on_tool_error = on_llm_error = on_retriever_error = on_chain_error
