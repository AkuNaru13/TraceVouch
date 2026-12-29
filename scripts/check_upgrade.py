"""Test a stopped v0.2.1 workspace copy, restart and rollback with synthetic data."""

import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
OLD = "5bbaac219cecd35170fad345e4ba8aad4350905f"  # v0.2.1


def exercise(stage):
    if stage not in {"seed", "upgrade", "restart", "rollback"} or not Path(
        os.environ["TRACEVOUCH_DB"]
    ).resolve().is_relative_to(ROOT / "build"):
        raise ValueError("Upgrade checks require an isolated build workspace")
    from fastapi.testclient import TestClient

    from src.api.main import app

    legacy = stage in {"seed", "rollback"}
    assert (app.version == "0.2.1") == legacy
    credentials = {
        "email": "upgrade@example.com",
        "password": os.environ["TEST_PASSWORD"],
    }
    with TestClient(app, headers={"X-API-KEY": os.environ["API_TOKEN"]}) as client:

        def call(method, url, **kwargs):
            response = client.request(method, url, **kwargs)
            response.raise_for_status()
            return response.json()

        action = "register" if stage == "seed" else "login"
        token = call("POST", "/auth/" + action, json=credentials)["access_token"]
        client.headers["Authorization"] = "Bearer " + token
        if stage == "seed":
            for case in ("order-cancel", "wrong-owner", "missing-owner"):
                call("POST", f"/scenarios/{case}/run")
            call(
                "POST",
                "/scenarios",
                json={
                    "name": "Preserve draft",
                    "description": "Migration fixture",
                    "steps": [
                        {
                            "id": "1",
                            "agent_name": "QA",
                            "action": "draft",
                            "observation": "pass",
                            "expected_verdict": "pass",
                        }
                    ],
                },
            )
        scenarios = call("GET", "/scenarios")
        assert len(scenarios) == 1 and scenarios[0]["name"] == "Preserve draft"
        assert scenarios[0]["steps"][0]["action"] == "draft"
        traces = call("GET", "/traces")
        expected = {
            "order-cancel": "pass",
            "wrong-owner": "fail",
            "missing-owner": "unknown",
        }
        if stage == "restart":
            expected["email-draft"] = "pass"
        actual = {t["id"].rsplit("-", 1)[0]: t["result"]["verdict"] for t in traces}
        assert len(traces) == len(expected) and actual == expected, actual
        if not legacy:
            counts = call("GET", "/dashboard/traces")["counts"]
            assert (
                counts["pass"] == len(expected) - 2
                and counts["fail"] == counts["unknown"] == 1
            )
        if stage == "upgrade":
            assert call("POST", "/scenarios/email-draft/run")["verdict"] == "pass"
        print(stage, app.version, actual)


def main():
    (ROOT / "build").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=ROOT / "build") as folder:
        base = Path(folder)
        old = base / "old"
        archive = base / "source.zip"
        subprocess.run(
            [
                "git",
                "archive",
                "--format=zip",
                "-o",
                str(archive),
                OLD,
                "src",
                "data/demos",
            ],
            cwd=ROOT,
            check=True,
        )
        with ZipFile(archive) as files:
            files.extractall(old)
        password = secrets.token_urlsafe(24)
        for stage in ("seed", "upgrade", "restart", "rollback"):
            if stage == "upgrade":
                shutil.copytree(base / "original", base / "backup")
                shutil.copytree(base / "backup", base / "candidate")
            workspace = {"seed": "original", "rollback": "backup"}.get(
                stage, "candidate"
            )
            source = old if stage in {"seed", "rollback"} else ROOT
            env = dict(
                os.environ,
                PYTHONPATH=str(source),
                TEST_PASSWORD=password,
                TRACEVOUCH_DB=str(base / workspace / "tracevouch.db"),
                API_TOKEN=secrets.token_urlsafe(32),
                JWT_SECRET=secrets.token_urlsafe(48),
            )
            subprocess.run(
                [sys.executable, "-B", __file__, stage], cwd=source, env=env, check=True
            )


if __name__ == "__main__":
    if len(sys.argv) == 1:
        main()
    else:
        exercise(sys.argv[1])
