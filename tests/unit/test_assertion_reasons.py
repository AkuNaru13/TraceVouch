import json
from unittest.mock import patch

import pytest

from src.tracevouch.assertions import REASONS, check, evaluate


@pytest.mark.parametrize(
    ("rule", "reason"),
    [
        ({"path": "", "op": "eq", "value": 1}, "invalid_path"),
        (
            {"step_id": "absent", "path": "action", "op": "eq", "value": 1},
            "missing_step",
        ),
        ({"path": "missing", "op": "eq", "value": 1}, "missing_field"),
        ({"path": "password", "op": "eq", "value": "private"}, "redacted"),
        ({"path": "name", "op": "eq"}, "missing_expected"),
        ({"path": "name", "op": "other", "value": 0}, "unsupported_operator"),
        ({"path": "name", "op": "gt", "value": 1}, "type_mismatch"),
        ({"path": "name", "op": "regex", "value": "a" * 257}, "pattern_too_long"),
        ({"path": "name", "op": "regex", "value": "["}, "invalid_pattern"),
    ],
)
def test_unknown_reason(rule, reason):
    result = evaluate({"name": "sample", "password": "private"}, [rule])
    evidence = result["results"][0]["evidence"]
    assert result["verdict"] == "unknown"
    assert evidence["reason"] == reason
    assert evidence["guidance"] == REASONS[reason]
    assert result["evidence"] == [evidence]
    assert "private" not in json.dumps(result)


def test_pattern_limit():
    with patch("src.tracevouch.assertions.regex.search", side_effect=TimeoutError):
        result = evaluate(
            {"name": "sample"}, [{"op": "regex", "path": "name", "value": "a"}]
        )
    assert result["evidence"][0]["reason"] == "pattern_limit"


@pytest.mark.parametrize("op", ["eq", "neq", "contains"])
def test_nested_masked_data_cannot_certify_comparison(op):
    value = [{"password": "private"}]
    result = evaluate({"items": value}, [{"op": op, "path": "items", "value": value}])
    assert result["verdict"] == "unknown"
    assert result["evidence"][0]["reason"] == "redacted"
    assert "private" not in json.dumps(result)


def test_known_checks_keep_original_evidence_shape():
    result = evaluate(
        {"record": {"password": "private"}},
        [
            {"op": "missing", "path": "absent"},
            {"op": "contains", "path": "record", "value": "password"},
            {"op": "eq", "path": "record.other", "value": 1},
        ],
    )
    assert [r["status"] for r in result["results"]] == ["pass", "pass", "unknown"]
    assert result["evidence"][0] == {"path": "absent", "present": False}
    assert check("gt", "a", 1) is None
