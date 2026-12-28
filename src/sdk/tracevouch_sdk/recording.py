"""Opt-in recording of agent and tool calls without their payloads."""

import asyncio
import inspect
import logging
from contextvars import ContextVar
from datetime import datetime, timezone
from functools import wraps
from threading import Lock
from time import perf_counter_ns
from uuid import uuid4

from .usage import cost

_active = ContextVar("tracevouch_run", default=None)
_log = logging.getLogger(__name__)


def record_usage(
    client, model, input_tokens, output_tokens, input_per_million, output_per_million
):
    context = _active.get()
    if context is None or context[0].client is not client:
        raise RuntimeError("Usage requires an active recording on this client")
    run, span = context
    # Count keys deliberately avoid the secret redactor's token pattern.
    call = {"model": model, "input_count": input_tokens, "output_count": output_tokens}
    if input_per_million is not None or output_per_million is not None:
        call.update(
            input_per_million=input_per_million, output_per_million=output_per_million
        )
    cost(call)
    with run.lock:
        if run.closed or span["status"] != "running":
            raise RuntimeError("This recording has finished")
        span.setdefault("model_calls", []).append(call)


class _Run:
    """Shared by the execution contexts descended from a single agent."""

    def __init__(self, client, name):
        self.client = client
        self.lock = Lock()
        self.closed = False
        self.origin = perf_counter_ns()
        self.spans = []
        self.steps = []
        self.trace = {
            "id": uuid4().hex,
            "name": name,
            "steps": self.steps,
            "final_response": None,
            "metadata": {
                "started_at": datetime.now(timezone.utc).isoformat(),
                "spans": self.spans,
            },
        }

        if client.agent_version is not None:
            self.trace["metadata"]["agent_version"] = client.agent_version

    def start(self, parent, label, is_agent):
        # A copied asyncio context can outlive the span it was created in.
        with self.lock:
            if self.closed or (parent and parent["status"] != "running"):
                return None
            start = perf_counter_ns()
            span = {
                "span_id": uuid4().hex[:16],
                "parent_span_id": parent["span_id"] if parent else None,
                "kind": "agent" if is_agent else "tool",
                "name": label,
                "agent_name": label
                if is_agent or parent is None
                else parent["agent_name"],
                "start_ms": (start - self.origin) // 1000 / 1000,
                "status": "running",
            }
            self.spans.append(span)
            step = None
            if not is_agent:
                step = self.add_step(span, f"tool-{len(self.steps) + 1}")
            return span, step, start

    def add_step(self, span, step_id):
        span["step_id"] = step_id
        step = {
            "id": step_id,
            "agent_name": span["agent_name"],
            "action": span["name"],
            "observation": {},
            "error": None,
        }
        self.steps.append(step)
        return step

    def end(self, span, step, start, error, *, snapshot=None):
        with self.lock:
            if self.closed:
                return None
            duration = (perf_counter_ns() - start) // 1000 / 1000
            span.update(duration_ms=duration, status="error" if error else "completed")
            if error:
                span["error_type"] = error
            observation = {"completed": error is None, "duration_ms": duration}
            if snapshot is not None:
                observation.update(snapshot)
            root = span["parent_span_id"] is None
            if root:
                self.closed = True
                for child in self.spans:
                    if child["status"] == "running":
                        child["status"] = "unfinished"
                        observation["completed"] = False
                        if not error:
                            span["status"] = "unfinished"
                self.trace["metadata"].update(observation)
                if error:
                    self.trace["metadata"]["error_type"] = error
                if not self.steps or (error and step is None):
                    step = self.add_step(span, "agent")
            if step is not None:
                step.update(observation=observation, error=error)
            return self.trace if root else None


def _instrument(client, name, is_agent, capture=None):
    def decorate(fn):
        if inspect.isgeneratorfunction(fn) or inspect.isasyncgenfunction(fn):
            raise TypeError("Streaming functions are not supported by the recorder")
        label = name or fn.__name__
        if not isinstance(label, str) or not label.strip() or len(label) > 128:
            raise ValueError("Use a public action name of 1 to 128 characters")

        def begin():
            context = _active.get()
            run, parent = context if context else (None, None)
            started = None
            if run is not None and run.client is client:
                started = run.start(parent, label, is_agent)
            if started is None:
                if not is_agent:
                    return None
                run = _Run(client, label)
                started = run.start(None, label, True)
            span, step, start = started
            token = _active.set((run, span))
            return run, span, step, start, token

        def finish(state, error, result):
            if state is None:
                return None
            run, span, step, start, token = state
            _active.reset(token)
            snapshot = capture.snapshot(result) if capture else None
            return run.end(span, step, start, error, snapshot=snapshot)

        def upload(trace):
            try:
                client.upload_trace(trace)
            except Exception:  # noqa: BLE001 - telemetry must never replace the agent outcome
                _log.warning("TraceVouch could not upload trace %s", trace["id"])

        @wraps(fn)
        def sync_call(*args, **kwargs):
            state = begin()
            error = result = None
            try:
                result = fn(*args, **kwargs)
                return result
            except BaseException as exc:
                error = type(exc).__name__
                raise
            finally:
                trace = finish(state, error, result)
                if trace is not None:
                    upload(trace)

        @wraps(fn)
        async def async_call(*args, **kwargs):
            state = begin()
            error = result = None
            try:
                result = await fn(*args, **kwargs)
                return result
            except BaseException as exc:
                error = type(exc).__name__
                raise
            finally:
                trace = finish(state, error, result)
                if trace is not None:
                    await asyncio.to_thread(upload, trace)

        return async_call if inspect.iscoroutinefunction(fn) else sync_call

    return decorate
