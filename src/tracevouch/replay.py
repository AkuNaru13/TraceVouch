from itertools import groupby

from .assertions import ABSENT, _incomplete, _masked, equal
from .models import redact_secrets


def replay_trace(trace: dict) -> list[dict]:
    return redact_secrets(trace)["steps"]


def _status(left, right):
    if _masked(left) or _masked(right):
        return "unknown"
    return "pass" if equal(left, right) else "fail"


def _verdict(statuses):
    return (
        "unknown" if "unknown" in statuses else "fail" if "fail" in statuses else "pass"
    )


def _index(trace):
    steps = trace["steps"]
    items = {}
    for pos, step in enumerate(steps, 1):
        key = step["id"]
        if not isinstance(key, str) or not key or key in items:
            raise ValueError("Invalid or duplicate step ID")
        items[key] = (pos, step)
    return items


def _spans(trace):
    metadata = trace.get("metadata")
    spans = metadata.get("spans") if isinstance(metadata, dict) else None
    return spans if isinstance(spans, list) else []


def _timings(trace):
    # Only the recorder's mirrored measurement is incidental. Application
    # fields with this name, including nested durations, remain evidence.
    timings = {}
    seen = set()
    for span in _spans(trace):
        if not isinstance(span, dict) or not isinstance(span.get("step_id"), str):
            continue
        step_id = span["step_id"]
        if step_id in seen:
            timings.pop(step_id, None)
            continue
        seen.add(step_id)
        duration = span.get("duration_ms")
        if type(duration) in (int, float) and duration >= 0:
            timings[step_id] = duration
    return timings


def _field(step, field, timings):
    value = step.get(field, None if field == "error" else ABSENT)
    if (
        field == "observation"
        and isinstance(value, dict)
        and type(value.get("completed")) is bool
        and step["id"] in timings
        and equal(value.get("duration_ms"), timings[step["id"]])
    ):
        return {k: v for k, v in value.items() if k != "duration_ms"}
    return value


def _otlp_index(trace, items):
    # OTLP emits parents before children and siblings in start order.
    # Never break an occurrence tie with an execution-specific span ID.
    paths, last, aligned = {}, {}, {}
    for span in _spans(trace):
        if not isinstance(span, dict):
            return None
        sid, parent = span.get("span_id"), span.get("parent_span_id")
        labels = tuple(span.get(k) for k in ("kind", "agent_name", "name"))
        start = span.get("start_ms")
        if (
            not isinstance(sid, str)
            or not sid
            or sid in paths
            or span.get("missing_parent_id")
            or (
                parent is not None
                and (not isinstance(parent, str) or parent not in paths)
            )
            or not all(isinstance(x, str) and x for x in labels)
            or type(start) not in (int, float)
        ):
            return None
        group = (paths.get(parent, ()), labels)
        previous, count = last.get(group, (None, 0))
        if previous is not None and start <= previous:
            return None
        last[group] = (start, count + 1)
        path = group[0] + ((labels, count),)
        paths[sid] = path
        if "step_id" in span:
            if span["step_id"] != sid or sid not in items:
                return None
            aligned[sid] = (start, path)
    if aligned.keys() != items.keys():
        return None
    # The exporter sorts simultaneous steps by random span ID. Use a stable
    # order only inside a tie, keeping recorded order across different starts.
    result = {}
    for _, group in groupby(items, key=lambda sid: aligned[sid][0]):
        for sid in sorted(group, key=lambda sid: aligned[sid][1]):
            result[aligned[sid][1]] = (len(result) + 1, items[sid][1])
    return result


def compare_with_baseline(current: dict, baseline: dict) -> dict:
    """Compare only sanitized evidence. Keep known changes alongside unknowns."""
    current, baseline = redact_secrets(current), redact_secrets(baseline)
    a, b = _index(current), _index(baseline)
    timings_a, timings_b = _timings(current), _timings(baseline)
    otlp = all(
        isinstance(t.get("metadata"), dict) and t["metadata"].get("source") == "otlp"
        for t in (current, baseline)
    )
    ambiguous = False
    if otlp:
        left, right = _otlp_index(baseline, b), _otlp_index(current, a)
        if left is None or right is None:
            ambiguous = True
            # No common key, even if an exporter reused an ID on both sides.
            a = {("candidate", k): v for k, v in a.items()}
            b = {("baseline", k): v for k, v in b.items()}
        else:
            a, b = right, left
    incomplete = _incomplete(current) or _incomplete(baseline)
    added = [a[k][1] for k in a if k not in b]
    removed = [b[k][1] for k in b if k not in a]
    changed, rows = [], []
    for key in dict.fromkeys([*b, *a]):
        fields = {}
        old_id = b[key][1]["id"] if key in b else None
        new_id = a[key][1]["id"] if key in a else None
        row = {"id": new_id or old_id}
        if otlp:
            row.update(baseline_id=old_id, candidate_id=new_id)
        if ambiguous:
            verdict = "unknown"
        elif key not in a or key not in b:
            verdict = "unknown" if incomplete else "fail"
        else:
            pos, step = a[key]
            original_pos, old = b[key]
            for field in sorted((step.keys() | old.keys()) - {"id"}):
                fields[field] = _status(
                    _field(old, field, timings_b), _field(step, field, timings_a)
                )
            if "fail" in fields.values():
                changed.append({**row, "current": step, "baseline": old})
            fields["position"] = _status(original_pos, pos)
            verdict = _verdict(fields.values())
        rows.append({**row, "verdict": verdict, "fields": fields})
    if not ambiguous and [k for k in a if k in b] != [k for k in b if k in a]:
        changed.append(
            {
                "field": "order",
                "current": [v[1]["id"] for v in a.values()],
                "baseline": [v[1]["id"] for v in b.values()],
            }
        )
    final = _status(
        current.get("final_response", ABSENT), baseline.get("final_response", ABSENT)
    )
    if final == "fail":
        changed.append({"field": "final_response"})
    reasons = []
    if ambiguous:
        added, removed = [], []
        reasons.append("ambiguous_alignment")
    if incomplete:
        reasons.append("incomplete_execution")
    if not rows:
        reasons.append("empty_trace")
    if _masked(current["steps"]) or _masked(baseline["steps"]) or final == "unknown":
        reasons.append("redacted")
    return {
        "added": added,
        "removed": removed,
        "changed": changed,
        "steps": rows,
        "final_response": final,
        "reasons": reasons,
        "verdict": "unknown"
        if reasons
        else _verdict([final, *(row["verdict"] for row in rows)]),
    }
