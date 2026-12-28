# Contributing to TraceVouch

Keep required spending at ₹0. No paid dependencies, subscriptions, services or credentials. Use synthetic data only. Never submit secrets, local databases or private recordings.

Use Python 3.13 in an activated virtual environment and Node 22. Run from the checkout root.

```sh
pip install -r requirements.txt ruff pip-audit
ruff check .
python scripts/audit.py
pytest tests/unit tests/integration tests/security -q
cd frontend
npm ci
npm run lint
npm audit --audit-level=high
npm run build
```

The Python wrapper runs pip-audit -r requirements.txt -f json. It queries public GitHub advisories by identifier for findings. Low and moderate findings warn. High, critical, unknown severity, skipped packages and failed lookups block CI.

For the smoke check, start uvicorn src.api.main:app --host 127.0.0.1 --port 8000 from the root. In another activated shell run pytest tests/e2e/smoke.py -q. Stop the server with Ctrl+C. CI starts and stops its own server.

Include tests for behavior changes and document verification in your pull request. CI runs for pull requests and pushes to main.

## Framework integration gate

The backend CI job runs synthetic LangChain, LangGraph and OpenAI Agents
tests in a separate environment after checking the base dependencies.
Install the base requirements and `requirements-frameworks.txt` in an
isolated test environment, then run `python scripts/check_frameworks.py`.
The command fails if any framework test is skipped. Keep provider keys
unset and LangSmith tracing disabled. No live model is needed.
