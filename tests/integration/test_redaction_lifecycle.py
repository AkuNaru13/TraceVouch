"""Synthetic markers only, including databases written under the previous policy."""

import json
from contextlib import closing

import pytest
from fastapi.testclient import TestClient
from tracevouch_sdk import CaptureProfile, TraceVouchClient

from src.api.main import app
from src.tracevouch import regression, storage
from src.tracevouch.models import MASK, redact_secrets

CANARY = "synthetic-private-419"
HEADERS = {"X-API-KEY": "dev-secret-token"}


def example():
    return {
        "id": "privacy",
        "name": "Synthetic",
        "steps": [
            {
                "id": "s",
                "agent_name": "A",
                "action": {"headers": [{"X-Api-Key": CANARY}]},
                "observation": {"apiKey": CANARY, "ok": True},
            }
        ],
        "metadata": {"sessionId": CANARY},
        "final_response": {"privateKey": CANARY},
    }


@pytest.mark.parametrize(
    "key",
    [
        "apiKey",
        "X-API-KEY",
        "Api.Key",
        "api key",
        "api__key",
        "Authorization",
        "Set-Cookie",
        "sessionId",
        "clientSecret",
        "credentials",
        "privateKey",
        "access_token",
        "passphrase",
        "passwd",
        "password",
        "ＡＰＩＫｅｙ",
    ],
)
def test_sensitive_key_variants(key):
    data = {"items": [{key: {"raw": CANARY}, "status": True}]}
    assert redact_secrets(data) == {"items": [{key: MASK, "status": True}]}
    assert CANARY in json.dumps(data)


def test_capture_and_sdk_before_transport(monkeypatch):
    sdk = TraceVouchClient()
    data = example()
    sent = []
    monkeypatch.setattr(sdk, "_request", lambda *a, **kw: sent.append(kw["json"]))
    sdk.validate_trace(data)
    sdk.upload_trace(data)
    sdk.create_scenario("test", "", data["steps"])
    sdk.update_scenario("test", data)
    sdk.run_assertion(
        "privacy", [{"path": "steps.0.observation.apiKey", "op": "eq", "value": CANARY}]
    )
    assert CANARY not in json.dumps(sent)
    assert data["steps"][0]["observation"]["apiKey"] == CANARY
    with pytest.raises(ValueError):
        CaptureProfile("safe", ("api__key",))


def test_import_to_storage_and_export():
    data = example()
    with TestClient(app, headers=HEADERS) as c:
        preview = c.post("/traces/validate", json=data).json()
        assert preview["valid"] and CANARY not in json.dumps(preview)
        csv = f's,A,read,"{{""X-Api-Key"":""{CANARY}""}}",pass'
        preview = c.post("/traces/validate?csv=true", json={"csv_text": csv}).json()
        assert (
            preview["valid"]
            and preview["redacted"]["steps"][0]["observation"]["X-Api-Key"] == MASK
        )
        assert c.post("/traces", json=data).status_code == 201
        rules = [{"path": "steps.0.observation.apiKey", "op": "eq", "value": CANARY}]
        report = c.post("/traces/privacy/assert", json=rules).json()
        assert report["verdict"] == "unknown" and CANARY not in json.dumps(report)
        assert CANARY not in c.get("/traces/privacy").text
        assert CANARY not in c.get("/traces").text
        scenario = {
            "name": "Fixture",
            "steps": [dict(data["steps"][0], expected_verdict="pass")],
        }
        saved = c.post("/scenarios", json=scenario)
        assert saved.status_code == 201 and CANARY not in saved.text
        assert CANARY not in c.get("/scenarios").text
    with closing(storage.get_connection()) as conn:
        assert CANARY not in "".join(conn.iterdump())
    regression.create_baseline(data)
    assert CANARY not in regression.path("privacy").read_text()


def test_legacy_rows_are_safe_on_read():
    data = example()
    step = data.pop("steps")[0]
    scenario = {
        "id": "old",
        "name": "Old",
        "steps": [dict(step, expected_verdict="pass")],
    }
    finding = {
        "rule": {"path": "steps.0.observation.apiKey", "value": CANARY},
        "actual": CANARY,
        "expected": CANARY,
        "status": "pass",
        "evidence": {"path": "steps.0.observation.apiKey"},
    }
    with closing(storage.get_connection()) as db, db:
        db.execute("INSERT INTO traces VALUES(?,?)", ("privacy", json.dumps(data)))
        db.execute("INSERT INTO steps VALUES(?,?,?)", ("privacy", 0, json.dumps(step)))
        db.execute(
            "INSERT INTO trace_results(trace_id,payload) VALUES(?,?)",
            ("privacy", json.dumps({"verdict": "pass", "results": [finding]})),
        )
        db.execute(
            "INSERT INTO scenarios(id,name_key,payload) VALUES(?,?,?)",
            ("old", "old", json.dumps(scenario)),
        )
    with TestClient(app, headers=HEADERS) as c:
        for endpoint in [
            "/traces",
            "/traces/privacy",
            "/scenarios",
            "/scenarios/old",
            "/scenarios/old/revisions/1",
        ]:
            response = c.get(endpoint)
            assert response.status_code == 200 and CANARY not in response.text
        assert c.get("/traces/privacy").json()["result"] is None


def test_embedded_json_does_not_leak_or_change_safe_text():
    safe = '  {"action": "read"}'
    private = json.dumps([{"headers": json.dumps({"apiKey": CANARY})}])
    assert redact_secrets([safe, private, "[not JSON]"]) == [safe, MASK, "[not JSON]"]


def test_safe_usage_and_credential_free_signals_survive():
    data = {
        "model_calls": [{"input_count": 123, "output_count": 42}],
        "signals": {"approved": True},
    }
    assert redact_secrets(data) == data


@pytest.mark.parametrize(
    "field,key",
    [("name", "Authorization"), ("key", "X-API-Key"), ("Name", "Set-Cookie")],
)
def test_header_pairs_are_masked_before_storage_and_export(field, key):
    trace = example()
    headers = [{field: key, "value": CANARY}, {"name": "Accept", "value": "text/plain"}]
    trace["steps"][0]["observation"] = {"headers": headers}
    assert redact_secrets(headers)[0]["value"] == MASK
    assert redact_secrets(headers)[1]["value"] == "text/plain"
    with TestClient(app, headers=HEADERS) as client:
        preview = client.post("/traces/validate", json=trace)
        assert preview.json()["valid"] and CANARY not in preview.text
        assert client.post("/traces", json=trace).status_code == 201
        assert CANARY not in client.get("/traces/privacy").text
    with closing(storage.get_connection()) as db:
        assert CANARY not in "".join(db.iterdump())


def test_legacy_assertion_cannot_echo_a_header_pair():
    path = "steps.0.observation.headers.0.value"
    trace = example()
    trace["steps"][0]["observation"] = {
        "headers": [{"name": "Authorization", "value": CANARY}]
    }
    with TestClient(app, headers=HEADERS) as c:
        assert c.post("/traces", json=trace).status_code == 201
        finding = {"rule": {"path": path}, "actual": CANARY}
        with closing(storage.get_connection()) as db, db:
            db.execute(
                "INSERT INTO trace_results(trace_id,payload) VALUES(?,?)",
                ("privacy", json.dumps({"verdict": "pass", "results": [finding]})),
            )
        response = c.get("/traces/privacy")
        assert response.json()["result"] is None and CANARY not in response.text

        page = storage.dashboard(20, 0, "", "*", "")
        assert page["items"][0]["result"] is None and page["counts"]["pass"] == 0


@pytest.mark.parametrize(
    "key", ["headers", "requestHeaders", "response_headers", "HTTP-Headers"]
)
def test_array_header_pairs_preserve_ordinary_lists(key, monkeypatch):
    trace = example()
    pairs = [
        ["Authorization", CANARY],
        ("X-API-Key", CANARY),
        ["Accept", "application/json"],
    ]
    trace["steps"][0]["observation"] = {
        key: pairs,
        "ordinary": [["Authorization", "label"]],
    }
    sdk = TraceVouchClient()
    monkeypatch.setattr(sdk, "_request", lambda *a, **kw: kw["json"])
    sent = sdk.upload_trace(trace)
    assert CANARY not in json.dumps(sent)
    assert pairs[0][1] == CANARY
    with TestClient(app, headers=HEADERS) as c:
        assert CANARY not in c.post("/traces/validate", json=trace).text
        assert c.post("/traces", json=trace).status_code == 201
        obs = c.get("/traces/privacy").json()["steps"][0]["observation"]
        assert obs[key] == [
            ["Authorization", MASK],
            ["X-API-Key", MASK],
            ["Accept", "application/json"],
        ]
        assert obs["ordinary"] == [["Authorization", "label"]]
    with closing(storage.get_connection()) as db:
        assert CANARY not in "".join(db.iterdump())


@pytest.mark.parametrize("suffix", ["", ".0"])
def test_header_operand_never_saved_or_returned(suffix):
    trace = example()
    pair = ["Authorization", CANARY]
    trace["steps"][0]["observation"] = {"headers": [pair]}
    path = "steps.0.observation.headers" + suffix
    rule = {"path": path, "op": "eq", "value": pair if suffix else [pair]}
    with TestClient(app, headers=HEADERS) as c:
        assert c.post("/traces", json=trace).status_code == 201
        response = c.post("/traces/privacy/assert", json=[rule])
        assert CANARY not in response.text
        assert response.json()["verdict"] == "unknown"
        assert c.get("/traces/privacy").json()["result"] == response.json()
        missing = c.post(
            "/traces/privacy/assert", json=[{"op": "missing", "path": path}]
        )
        assert missing.json()["verdict"] == "fail"
        assert c.get("/traces/privacy").json()["result"] == missing.json()
        with closing(storage.get_connection()) as db:
            assert (
                CANARY
                not in db.execute("SELECT payload FROM trace_results").fetchone()[0]
            )


def test_upgrade_rechecks_cached_header_verdict():
    trace = example()
    pair = ["Authorization", CANARY]
    trace["steps"][0]["observation"] = {"headers": [pair]}
    finding = {
        "rule": {"path": "steps.0.observation.headers.0"},
        "actual": pair,
        "status": "pass",
    }
    with TestClient(app, headers=HEADERS) as c:
        assert c.post("/traces", json=trace).status_code == 201
        with closing(storage.get_connection()) as db, db:
            db.execute("PRAGMA user_version=1")
            rid = db.execute(
                "INSERT INTO trace_results(trace_id,payload) VALUES(?,?)",
                ("privacy", json.dumps({"verdict": "pass", "results": [finding]})),
            ).lastrowid
            db.execute("INSERT INTO trace_verdicts VALUES('privacy',?,'pass')", (rid,))
        assert storage.dashboard(20, 0, "", "*", "")["counts"]["unscored"] == 1
        assert c.get("/traces/privacy").json()["result"] is None


@pytest.mark.parametrize("suffix", ["", ".0", "[0]"])
def test_sdk_masks_header_rules_even_without_recorded_evidence(monkeypatch, suffix):
    sdk = TraceVouchClient()
    monkeypatch.setattr(sdk, "_request", lambda *a, **kw: kw["json"])
    pair = ["Authorization", CANARY]
    rule = {
        "field": "steps[0].observation.requestHeaders" + suffix,
        "expected": pair if suffix else [pair],
        "op": "eq",
    }
    assert CANARY not in json.dumps(sdk.run_assertion("privacy", [rule]))
    assert pair[1] == CANARY
    legacy = {
        "verdict": "pass",
        "results": [{"rule": rule, "expected": rule["expected"]}],
    }
    assert storage._safe_result(json.dumps(legacy), {}) is None
    rule["field"] = "steps[0].observation.labels"
    assert sdk.run_assertion("privacy", [rule])["rules"] == [rule]
