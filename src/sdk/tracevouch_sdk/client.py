import os
import re
from urllib.parse import quote

import httpx

from .capture import CaptureProfile
from .csv_import import parse_csv
from .recording import _instrument, record_usage
from .redaction import redact_rules, redact_secrets


class TraceVouchClient:
    def __init__(
        self,
        base_url="http://127.0.0.1:8000",
        api_key: str | None = None,
        *,
        agent_version: str | None = None,
    ):
        if agent_version is not None and (
            not isinstance(agent_version, str)
            or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._+-]{0,63}", agent_version)
        ):
            raise ValueError(
                "Use a public agent version of 1 to 64 letters, digits, dots, underscores, plus signs or hyphens starting with a letter or digit"
            )
        self._agent_version = agent_version
        self.headers = {
            "X-API-KEY": api_key if api_key is not None else os.getenv("API_TOKEN", "")
        }
        self.base = base_url.rstrip("/")

    @property
    def agent_version(self) -> str | None:
        return self._agent_version

    def openai_agents_processor(self, *, rates=None):
        """Build a local processor without changing the SDK's global configuration."""
        from .openai_agents import TraceVouchProcessor

        return TraceVouchProcessor(self, rates)

    def langchain_callback(self, *, rates=None):
        """Pass this handler in a LangChain runnable's callbacks list."""
        from .langchain import TraceVouchCallback

        return TraceVouchCallback(self, "langchain", rates)

    def langgraph_callback(self, *, rates=None):
        """Capture graph nodes, nested chains, models and tools."""
        from .langchain import TraceVouchCallback

        return TraceVouchCallback(self, "langgraph", rates)

    def _request(self, method, path, **kwargs):
        r = httpx.request(
            method,
            self.base + path,
            headers=kwargs.pop("headers", self.headers),
            trust_env=False,
            timeout=10,
            **kwargs,
        )
        r.raise_for_status()
        return None if r.status_code == 204 else r.json()

    def _authenticate(self, action, email, password):
        self.headers.pop("Authorization", None)
        result = self._request(
            "POST", "/auth/" + action, json={"email": email, "password": password}
        )
        self.headers["Authorization"] = "Bearer " + result["access_token"]
        return result

    def login(self, email: str, password: str) -> dict:
        return self._authenticate("login", email, password)

    def signup(self, email: str, password: str) -> dict:
        return self._authenticate("register", email, password)

    def get_me(self) -> dict:
        return self._request("GET", "/auth/me")

    def logout(self) -> None:
        if "Authorization" in self.headers:
            try:
                self._request("POST", "/auth/logout")
            finally:
                self.headers.pop("Authorization", None)

    def list_my_traces(self, limit=20, offset=0, *, cursor=None) -> dict:
        return self._request(
            "GET",
            "/traces/my",
            params={
                "limit": limit,
                "offset": offset,
                **({"cursor": cursor} if cursor is not None else {}),
            },
        )

    def list_my_scenarios(self, limit=20, offset=0, *, cursor=None) -> dict:
        return self._request(
            "GET",
            "/scenarios/my",
            params={
                "limit": limit,
                "offset": offset,
                **({"cursor": cursor} if cursor is not None else {}),
            },
        )

    def get_scene_data(self, trace_id: str) -> dict:
        """Return ordered step positions and verdicts for the signed-in user."""
        return self._request(
            "GET", "/traces/" + quote(trace_id, safe="") + "/visualize"
        )

    def otlp_http_options(self) -> dict:
        """Options for OTLPSpanExporter. Recreate the exporter after login changes."""
        if "Authorization" not in self.headers:
            raise RuntimeError("Sign in before configuring the exporter")
        return {"endpoint": self.base + "/v1/traces", "headers": self.headers.copy()}

    def record(self, name: str | None = None):
        """Start a trace or attach a child agent to the current run."""
        return _instrument(self, name, is_agent=True)

    def tool(self, name: str | None = None, *, capture: CaptureProfile | None = None):
        """Record an action within this client's active agent run."""
        if capture is not None and type(capture) is not CaptureProfile:
            raise TypeError("capture must be a CaptureProfile")
        return _instrument(self, name, is_agent=False, capture=capture)

    def record_usage(
        self,
        *,
        model: str,
        input_tokens: int,
        output_tokens: int,
        input_per_million: float | None = None,
        output_per_million: float | None = None,
    ) -> None:
        """Report one model call inside a decorated function. Rates are USD per million."""
        record_usage(
            self,
            model,
            input_tokens,
            output_tokens,
            input_per_million,
            output_per_million,
        )

    def usage(self) -> dict:
        """Current UTC month across the signed-in workspace."""
        return self._request("GET", "/usage")

    def set_budget(
        self,
        monthly_usd: float | None,
        warning_percent: int = 80,
        *,
        agent: str | None = None,
    ) -> dict:
        """Set a monthly alert, or clear it with None. Omit agent for workspace totals."""
        return self._request(
            "PUT",
            "/usage/budget",
            json={
                "agent": agent,
                "monthly_usd": monthly_usd,
                "warning_percent": warning_percent,
            },
        )

    def upload_trace(self, trace: dict) -> dict:
        return self._request("POST", "/traces", json=redact_secrets(trace))

    def validate_trace(self, trace: dict) -> dict:
        return self._request("POST", "/traces/validate", json=redact_secrets(trace))

    def import_trace_csv(self, csv_text: str) -> dict:
        """Inspect CSV rows offline without uploading or saving a trace."""
        return parse_csv(csv_text)[0]

    def _pages(self, path, limit, offset):
        if limit is not None and limit < 1:
            raise ValueError("limit must be positive")
        rows = []
        cursor = "0"
        while True:
            size = 100 if limit is None else min(100, limit - len(rows))
            page = self._request(
                "GET", path, params={"limit": size, "offset": offset, "cursor": cursor}
            )
            if isinstance(page, list):
                # A short legacy response is complete. Never mix offset and cursor pages.
                if (
                    cursor != "0"
                    or len(page) > size
                    or (len(page) == size and limit != size)
                ):
                    raise ValueError("Upgrade the server for cursor pagination")
                return page
            items = page["items"]
            next_cursor = page["next_cursor"]
            if len(items) > size or (
                next_cursor is not None
                and (
                    len(items) != size
                    or not re.fullmatch(r"[1-9][0-9]{0,18}", str(next_cursor))
                    or (cursor != "0" and int(next_cursor) >= int(cursor))
                )
            ):
                raise ValueError("Server returned an invalid page")
            rows.extend(items)
            if next_cursor is None or len(rows) == limit:
                return rows
            cursor, offset = next_cursor, 0

    def list_traces(self, limit: int | None = None, offset: int = 0) -> list[dict]:
        return self._pages("/traces", limit, offset)

    def get_trace(self, id: str, *, with_revision: bool = False) -> dict:
        return self._request(
            "GET",
            "/traces/by-id/my" if id == "my" else "/traces/" + quote(id, safe=""),
            **({"params": {"with_revision": True}} if with_revision else {}),
        )

    def run_assertion(
        self, trace_id: str, rules: list[dict], *, trace_revision: str | None = None
    ) -> dict:
        payload = {"rules": redact_rules(rules)}
        if trace_revision is not None:
            payload["trace_revision"] = trace_revision
        return self._request(
            "POST",
            "/traces/" + quote(trace_id, safe="") + "/assert",
            json=payload,
        )

    def list_scenarios(self, limit: int | None = None, offset: int = 0) -> list[dict]:
        return self._pages("/scenarios", limit, offset)

    def get_scenario(self, id: str) -> dict:
        return self._request("GET", "/scenarios/" + quote(id, safe=""))

    def get_scenario_baseline(self, id: str) -> dict | None:
        return self._request("GET", f"/scenarios/{quote(id, safe='')}/baseline")

    def set_scenario_baseline(
        self, id: str, run_id: str, *, previous: str | None = None
    ) -> dict:
        return self._request(
            "PUT",
            f"/scenarios/{quote(id, safe='')}/baseline",
            json={"run_id": run_id, "previous": previous},
        )

    def clear_scenario_baseline(self, id: str, run_id: str) -> None:
        self._request(
            "DELETE",
            f"/scenarios/{quote(id, safe='')}/baseline",
            params={"run_id": run_id},
        )

    def list_scenario_runs(
        self, id: str, limit: int = 20, offset: int = 0
    ) -> list[dict]:
        return self._request(
            "GET",
            f"/scenarios/{quote(id, safe='')}/runs",
            params={"limit": limit, "offset": offset},
        )

    def get_scenario_run(self, id: str, run_id: str) -> dict:
        return self._request(
            "GET", f"/scenarios/{quote(id, safe='')}/runs/{quote(run_id, safe='')}"
        )

    def list_scenario_revisions(
        self, id: str, limit: int = 50, offset: int = 0
    ) -> list[dict]:
        return self._request(
            "GET",
            "/scenarios/" + quote(id, safe="") + "/revisions",
            params={"limit": limit, "offset": offset},
        )

    def get_scenario_revision(self, id: str, revision: int) -> dict:
        return self._request(
            "GET", f"/scenarios/{quote(id, safe='')}/revisions/{int(revision)}"
        )

    def run_scenario_revision(self, id: str, revision: int) -> dict:
        return self._request(
            "POST", f"/scenarios/{quote(id, safe='')}/revisions/{int(revision)}/run"
        )

    def run_scenarios(self, ids: list[str]) -> dict:
        return self._request("POST", "/scenarios/run", json={"ids": ids})

    def create_scenario(self, name: str, description: str, steps: list[dict]) -> dict:
        return self._request(
            "POST",
            "/scenarios",
            json=redact_secrets(
                {"name": name, "description": description, "steps": steps}
            ),
        )

    def update_scenario(self, id: str, payload: dict) -> dict:
        return self._request(
            "PUT", "/scenarios/" + quote(id, safe=""), json=redact_secrets(payload)
        )

    def delete_scenario(self, id: str) -> None:
        self._request("DELETE", "/scenarios/" + quote(id, safe=""))

    def run_scenario(self, id: str, api_key: str | None = None) -> dict:
        headers = (
            self.headers if api_key is None else {**self.headers, "X-API-KEY": api_key}
        )
        return self._request(
            "POST", "/scenarios/" + quote(id, safe="") + "/run", headers=headers
        )
