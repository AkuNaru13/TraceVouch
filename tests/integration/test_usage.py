import secrets
from datetime import datetime, timezone
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from tracevouch_sdk import TraceVouchClient

from src.api.main import app


@pytest.fixture
def client(monkeypatch):
    with TestClient(app) as server:

        def request(method, url, **kwargs):
            response = server.request(
                method, url, headers=kwargs["headers"], json=kwargs.get("json")
            )

            return httpx.Response(
                response.status_code,
                content=response.content,
                request=httpx.Request(method, url),
            )

        monkeypatch.setattr("tracevouch_sdk.client.httpx.request", request)
        yield TraceVouchClient()


def login(client, name="one"):
    client.signup(name + "@example.com", secrets.token_urlsafe(18))


def test_demo_names_and_estimated_usage(client):
    login(client)
    names = set()
    for code in ("order-cancel", "wrong-owner", "missing-owner", "email-sent",
                 "email-draft", "code-approval", "page-published"):
        result = client.run_scenario(code)
        trace = client.get_trace(result["id"])
        assert trace["metadata"]["synthetic"] is True
        names.add(trace["name"])
    assert len(names) == 7
    workspace = client.set_budget(0.01)
    assert workspace["total"]["status"] == "below"
    assert workspace["total"]["calls"] == workspace["total"]["estimated_usd"] == 0
    assert workspace["agents"] == workspace["models"] == []
    report = workspace["demo"]
    assert report["total"]["calls"] == 7
    assert report["total"]["estimated_usd"] > 0
    assert len(report["agents"]) == 4
    assert all(row["input_tokens"] and row["output_tokens"] for row in report["agents"])
    assert report["total"]["estimated_usd"] > 0.01

    @client.record("Real")
    def real():
        client.record_usage(model="synthetic-demo", input_tokens=5000, output_tokens=0,
                            input_per_million=2, output_per_million=0)

    real()
    mixed = client.usage()
    assert mixed["demo"] == report
    assert mixed["total"]["estimated_usd"] == 0.01
    assert mixed["total"]["status"] == "reached"


def test_breakdowns_and_alerts(client):
    login(client)

    @client.tool()
    def search():
        client.record_usage(
            model="alpha",
            input_tokens=2000,
            output_tokens=1000,
            input_per_million=2,
            output_per_million=6,
        )

    @client.record("Research")
    def research():
        search()
        search()

    @client.record("Coordinator")
    def run():
        client.record_usage(
            model="beta",
            input_tokens=10000,
            output_tokens=0,
            input_per_million=2,
            output_per_million=0,
        )
        research()

    run()
    report = client.usage()
    total = report["total"]
    assert total == {
        "input_tokens": 14000,
        "output_tokens": 2000,
        "calls": 3,
        "estimated_usd": 0.04,
        "unpriced": 0,
        "partial": 0,
    }
    assert [(a["name"], a["estimated_usd"]) for a in report["agents"]] == [
        ("Coordinator", 0.02),
        ("Research", 0.02),
    ]
    assert [(m["name"], m["calls"]) for m in report["models"]] == [
        ("alpha", 2),
        ("beta", 1),
    ]
    assert client.set_budget(0.05, 80)["total"]["status"] == "warning"
    assert client.set_budget(0.05, 81)["total"]["status"] == "below"
    assert client.set_budget(0.02, agent="Research")["agents"][1]["status"] == "reached"
    assert client.usage()["agents"][1]["budget"]["monthly_usd"] == 0.02
    assert "budget" not in client.set_budget(None, agent="Research")["agents"][1]
    with patch("src.tracevouch.usage.datetime") as clock:
        clock.now.return_value = datetime(2099, 1, 1, tzinfo=timezone.utc)
        report = client.usage()
        assert report["total"]["calls"] == 0 and report["total"]["status"] == "below"
    login(client, "two")
    report = client.usage()
    assert report["agents"] == [] and "budget" not in report["total"]


def test_unpriced_and_zero(client):
    login(client)

    @client.record()
    def agent():
        client.record_usage(
            model="local",
            input_tokens=7,
            output_tokens=2,
            input_per_million=0,
            output_per_million=0,
        )
        client.record_usage(model="unknown", input_tokens=12, output_tokens=8)

    agent()
    total = client.set_budget(2)["total"]
    assert total["unpriced"] == 1 and total["status"] == "incomplete"
    assert total["input_tokens"] == 19 and total["output_tokens"] == 10


def test_auth_and_scope(client):
    for action in (client.usage, lambda: client.set_budget(1)):
        with pytest.raises(httpx.HTTPStatusError) as exc:
            action()
        assert exc.value.response.status_code == 401
    with pytest.raises(RuntimeError):
        client.record_usage(model="x", input_tokens=0, output_tokens=0)


def test_invalid_budgets(client):
    login(client)
    for kwargs in (
        {"monthly_usd": -1},
        {"monthly_usd": 0.001},
        {"monthly_usd": 1, "warning_percent": 101},
        {"monthly_usd": 1, "agent": " "},
    ):
        with pytest.raises(httpx.HTTPStatusError) as exc:
            client.set_budget(**kwargs)
        assert exc.value.response.status_code == 422


@pytest.mark.parametrize(
    "values",
    [
        {"input_tokens": -1},
        {"output_tokens": True},
        {"input_per_million": 3},
        {"input_per_million": -1, "output_per_million": 1},
        {"model": ""},
    ],
)
def test_bad_usage(client, values):
    @client.record()
    def agent():
        with pytest.raises(ValueError):
            client.record_usage(
                **{"model": "test", "input_tokens": 1, "output_tokens": 2, **values}
            )

    agent()
    trace = client.list_traces()[0]
    trace.pop("result", None)
    assert "model_calls" not in trace["metadata"]["spans"][0]
    trace["metadata"]["spans"][0]["model_calls"] = [
        {"model": "x", "input_count": -1, "output_count": 2}
    ]
    assert not client.validate_trace(trace)["valid"]


def upload_usage(client, spans):
    return client.upload_trace(
        {
            "id": "usage",
            "name": "Usage",
            "final_response": None,
            "steps": [
                {"id": "s", "agent_name": "A", "action": "call", "observation": "ok"}
            ],
            "metadata": {"spans": spans},
        }
    )


def test_legacy_partial_usage_does_not_claim_below_budget(client):
    login(client)
    upload_usage(client, [{"agent_name": "A", "partial_usage": True}])
    client.set_budget(1, agent="A")
    client.set_budget(1, agent="B")
    report = client.set_budget(1)
    a, b = report["agents"]
    assert report["total"]["status"] == a["status"] == "incomplete"
    assert b["status"] == "below"
    assert (
        report["total"]["partial"]
        == a["partial"]
        == report["models"][0]["partial"]
        == 1
    )
    assert report["models"][0]["name"] == "unspecified"


@pytest.mark.parametrize(
    ("count", "status"),
    [(0, "incomplete"), (799, "incomplete"), (800, "warning"), (1000, "reached")],
)
def test_partial_counts_and_thresholds(client, count, status):
    login(client)
    upload_usage(
        client,
        [
            {
                "agent_name": "A",
                "partial_usage": True,
                "partial_calls": [
                    {
                        "model": "alpha",
                        "input_count": count,
                        "input_per_million": 1000,
                        "output_per_million": 2,
                    }
                ],
                "model_calls": [{"model": "beta", "input_count": 2, "output_count": 3}],
            }
        ],
    )
    client.set_budget(1, agent="A")
    report = client.set_budget(1)
    for row in (report["total"], report["agents"][0]):
        assert row["status"] == status
        assert row["partial"] == 1 and row["calls"] == 2 and row["unpriced"] == 1
        assert row["missing_output"] == 1 and "missing_input" not in row
        assert row["input_tokens"] == count + 2 and row["output_tokens"] == 3
        assert row["estimated_usd"] == count / 1000
    assert report["models"][0]["partial"] == 1
    assert report["models"][1]["partial"] == 0


@pytest.mark.parametrize(
    "invalid",
    [
        {"input_count": -1},
        {"output_count": True},
        {"input_count": 1, "output_count": 2},
    ],
)
def test_invalid_partial_calls_rejected(client, invalid):
    login(client)
    with pytest.raises(httpx.HTTPStatusError) as exc:
        upload_usage(
            client,
            [{"agent_name": "A", "partial_calls": [{"model": "alpha", **invalid}]}],
        )
    assert exc.value.response.status_code == 422


def test_skipped_legacy_usage_prevents_below_status():
    import json
    from contextlib import closing

    from src.tracevouch import storage, usage

    month = datetime.now(timezone.utc).strftime("%Y-%m")
    with closing(storage.get_connection()) as db, db:
        data = {
            "metadata": {
                "saved_at": month + "-01",
                "spans": [{"agent_name": "A", "model_calls": "malformed"}],
            }
        }
        db.execute("INSERT INTO traces VALUES(?,?)", ("old", json.dumps(data)))
    usage.configure(usage.Budget(monthly_usd=1))
    usage.configure(usage.Budget(agent="A", monthly_usd=1))
    report = usage.summary()
    assert report["skipped"] == 1
    assert report["total"]["status"] == report["agents"][0]["status"] == "incomplete"
