import regex

from src.sdk.tracevouch_sdk.redaction import redact_rules, sensitive

from .models import MASK, redact_secrets

ABSENT = object()
UNCAPTURED = object()
INVALID = object()
MISSING_PARENT = object()


def _incomplete(trace):
    metadata = trace.get("metadata")
    if not isinstance(metadata, dict):
        return False
    if metadata.get("completed") is False:
        return True
    spans = metadata.get("spans")
    return isinstance(spans, list) and any(
        isinstance(span, dict)
        and (
            span.get("status") in ("running", "unfinished")
            or span.get("missing_parent_id")
        )
        for span in spans
    )


def lookup(value, path, *, coverage=False):
    signals = False
    # Brackets are numeric indexes. A malformed path cannot prove absence.
    normalized = regex.sub(r"(?<=[^.\[])\[([0-9]+)\](?=[.\[]|$)", r".\1", path)
    if (
        "[" in normalized
        or "]" in normalized
        or any(not part.strip() for part in normalized.split("."))
    ):
        return INVALID if coverage else ABSENT
    for key in normalized.split("."):
        if value is ABSENT:
            return MISSING_PARENT if coverage else ABSENT
        if isinstance(value, dict):
            if signals and key not in value:
                return UNCAPTURED
            signals = coverage and key == "signals" and "capture_profile" in value
            value = value.get(key, ABSENT)
        elif isinstance(value, list):
            if key.isdecimal() and len(key) < 10:
                value = value[int(key)] if int(key) < len(value) else ABSENT
            else:
                value = next(
                    (v for v in value if isinstance(v, dict) and v.get("id") == key),
                    ABSENT,
                )
        else:
            return INVALID if coverage else ABSENT
        if value == MASK:
            return MASK
    return value


def equal(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(equal(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(equal(x, y) for x, y in zip(a, b))
    return a == b


REASONS = {
    "action_coverage": "Use a completed recording with a named action for every step.",
    "not_captured": "This flag was not captured. Check the capture profile and return a Boolean value.",
    "incomplete_execution": "The recording is incomplete. Wait for all calls to finish and check a complete trace.",
    "missing_parent": "A parent field or step is absent. Check the path before testing for a missing field.",
    "invalid_path": "Check the field path and indexes. A scalar value has no child fields.",
    "missing_step": "This step ID was not recorded. Check the ID or capture the step.",
    "missing_field": "This field was not recorded. Check the path or capture the field.",
    "redacted": "This check depends on masked data. Check a non-sensitive field instead.",
    "missing_expected": "Enter an expected value for this comparison.",
    "unsupported_operator": "Choose a supported comparison operator.",
    "type_mismatch": "The comparison does not support these types. Check the field and expected value types.",
    "pattern_too_long": "Shorten the regular expression to at most 256 characters.",
    "invalid_pattern": "Correct the regular expression syntax.",
    "pattern_limit": "The regular expression hit a safety limit. Simplify the pattern.",
}


def _masked(value):
    if isinstance(value, dict):
        return any(_masked(v) for v in value.values())
    if isinstance(value, list):
        return any(_masked(v) for v in value)
    return value == MASK


def protected_operand(actual, op, expected):
    # Dictionary membership checks inspect only the key.
    return not (
        op == "contains" and isinstance(actual, dict) and isinstance(expected, str)
    ) and _masked(actual)


def _compare(op, a, b):
    """Return a boolean or a stable reason code without echoing input values."""
    if a == MASK:
        return "redacted"
    if op == "missing":
        return a is ABSENT
    if a is ABSENT:
        return "missing_field"
    if b is ABSENT:
        return "missing_expected"
    if op not in ("eq", "neq", "gt", "lt", "contains", "regex"):
        return "unsupported_operator"
    # A masked child cannot establish equality or inequality of whole objects.
    if _masked(b) or (not (op == "contains" and isinstance(a, dict)) and _masked(a)):
        return "redacted"
    if op in ("eq", "neq"):
        return equal(a, b) if op == "eq" else not equal(a, b)
    if op in ("gt", "lt") and type(a) in (int, float) and type(b) in (int, float):
        return a > b if op == "gt" else a < b
    if op == "contains":
        if isinstance(a, list):
            return any(equal(x, b) for x in a)
        if isinstance(a, (dict, str)) and isinstance(b, str):
            return b in a
    if op == "regex" and isinstance(a, str) and isinstance(b, str):
        if len(b) > 256:
            return "pattern_too_long"
        try:
            return bool(regex.search(b, a, timeout=0.05))
        except regex.error:
            return "invalid_pattern"
        except (TimeoutError, OverflowError, RecursionError):
            return "pattern_limit"
    return "type_mismatch"


def check(op, a, b):
    outcome = _compare(op, a, b)
    return outcome if isinstance(outcome, bool) else None


def target_step(trace, rule):
    steps = trace.get("steps", [])
    if "step_id" in rule:
        return next(
            (step for step in steps if step.get("id") == rule["step_id"]), ABSENT
        )
    path = rule.get("path", rule.get("field"))
    if not isinstance(path, str):
        return ABSENT
    match = regex.match(r"^steps(?:\.([^.[\]]+)|\[([0-9]+)\])(?=\.|\[|$)", path)
    return lookup(steps, match[1] or match[2]) if match else ABSENT


def _forbidden_action(trace, expected, incomplete):
    if expected == MASK:
        return MASK, "redacted"
    if not isinstance(expected, str) or not expected.strip():
        return ABSENT, "missing_expected"
    steps = trace.get("steps")
    if not isinstance(steps, list) or not steps:
        return ABSENT, "action_coverage"
    metadata = trace.get("metadata")
    complete = isinstance(metadata, dict) and metadata.get("completed") is True
    for step in steps:
        action = step.get("action") if isinstance(step, dict) else None
        if action == expected:
            return action, False
        if not isinstance(action, str) or not action.strip() or action == MASK:
            complete = False
    if incomplete or not complete:
        return ABSENT, "action_coverage"
    return ABSENT, True


def evaluate(trace: dict, rules: list[dict]) -> dict:
    trace = redact_secrets(trace)
    incomplete = _incomplete(trace)
    results = []
    for rule in redact_rules(rules):
        op = rule.get("op", rule.get("operator"))
        path = rule.get("path", rule.get("field"))
        source = target_step(trace, rule) if "step_id" in rule else trace
        expected = rule.get("value", rule.get("expected", ABSENT))
        actual = (
            lookup(source, path, coverage=True)
            if isinstance(path, str) and path
            else ABSENT
        )
        invalid = actual is INVALID
        missing_parent = actual is MISSING_PARENT
        uncaptured = actual is UNCAPTURED
        if invalid or missing_parent or uncaptured:
            actual = ABSENT
        if protected_operand(actual, op, expected) or sensitive(path):
            if sensitive(path) and actual is not ABSENT:
                actual = MASK
            rule = {
                k: MASK if k in ("value", "expected") else v for k, v in rule.items()
            }
            expected = MASK
        evidence = {"path": path, "present": actual is not ABSENT}
        if invalid or not isinstance(path, str) or not path.strip():
            outcome = "invalid_path"
        elif op == "forbidden_action":
            if path != "steps.*.action" or "step_id" in rule:
                outcome = "invalid_path"
            else:
                actual, outcome = _forbidden_action(trace, expected, incomplete)
                evidence["present"] = actual is not ABSENT
        elif uncaptured:
            outcome = "not_captured"
        elif source is ABSENT:
            outcome = "missing_step"
        elif incomplete and actual is ABSENT:
            outcome = "incomplete_execution"
        elif missing_parent:
            outcome = "missing_parent"
        else:
            outcome = _compare(op, actual, expected)
        if isinstance(outcome, str):
            status = "unknown"
            evidence.update(reason=outcome, guidance=REASONS[outcome])
        else:
            status = "pass" if outcome else "fail"
        results.append(
            {
                "rule": rule,
                "status": status,
                "expected": None if expected is ABSENT else expected,
                "actual": None if actual is ABSENT else actual,
                "evidence": evidence,
            }
        )
    statuses = [r["status"] for r in results]
    verdict = (
        "unknown"
        if not statuses or "unknown" in statuses
        else "fail"
        if "fail" in statuses
        else "pass"
    )
    result = {
        "verdict": verdict,
        "results": results,
        "evidence": [r["evidence"] for r in results],
    }
    # Positive checks on recorded facts cannot certify the entire run.
    if incomplete and verdict == "pass":
        result.update(
            verdict="unknown",
            reason="incomplete_execution",
            guidance=REASONS["incomplete_execution"],
        )
    return result
