# Local deployment

## Prerequisites

Use Git, GNU Make, Bash, curl, Python 3.13 and Node.js 22.12+ with npm. The SDK supports Python 3.10+, but use 3.13 for the pinned application dependencies. Node 18 is too old for this Vite version. Install Chrome for the browser smoke check. Docker Engine with Compose v2 is optional. On Windows, use PowerShell for the native commands below or MSYS2 with GNU Make for the Bash commands. Install Edge for the optional Edge smoke check.

> **Known limitations**
> Local use only. The archive contains source, not installed dependencies. Initial installation needs access to package registries.

## Quick start

Extract the archive into an empty folder and work from that folder. Generate a random key privately with `python -c "import secrets; print(secrets.token_urlsafe(32))"` and save it in your password manager. Use a different key per installation. In the ignored root `.env`, set `API_TOKEN` to that value (at least 32 printable ASCII characters without spaces). Keep this file private. Anyone with the key can register and use the shared SDK workspace.

With Docker run `make up`. Stop with `make down`.

For native use, install development dependencies too. The frontend lockfile includes axe-core for browser checks. Do not use `--omit=dev`.

### Windows PowerShell

Run from the extracted project root. These commands work without activating the virtual environment.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
.\.venv\Scripts\python.exe -m uvicorn src.api.main:app --env-file .env --no-proxy-headers --host 127.0.0.1 --port 8000
```

In a second PowerShell window at the same root, run `npm.cmd --prefix frontend run dev -- --host 127.0.0.1 --port 5173`. Stop both servers with Ctrl+C before verification.

### Bash

```bash
python -m venv .venv
source .venv/bin/activate  # Windows Bash uses source .venv/Scripts/activate
python -m pip install -r requirements.txt
npm --prefix frontend ci
```

Start both services from the activated shell.

```bash
uvicorn src.api.main:app --env-file .env --no-proxy-headers --host 127.0.0.1 --port 8000 &
(cd frontend && npm run dev -- --host 127.0.0.1 --port 5173)
```

Open [TraceVouch](http://localhost:5173), sign up and open the dashboard. Use the same browser hostname throughout. Check [API health](http://127.0.0.1:8000/health). Set a private API_TOKEN before startup and enter the same key at signup.

## Upgrade from v0.2.1

1. Record the account email, number of traces and saved scenarios, and an example verdict. Stop both services and any writers. Keep the old source and configuration for rollback. Never run `make reset` or `docker compose down -v` during an upgrade.
2. Back up the stopped installation and choose the matching storage procedure below. Keep backups private and separate from the checkout. Work on a copy.
3. Install the new dependencies in a fresh environment using [Quick start](#quick-start). Set a new random `API_TOKEN` in the new root `.env`. The old default key no longer works. Give the same key to SDK clients and use SDK 0.3.3.
4. Start the new version, log in with your existing email and password, and check the counts and verdict before adding data. An empty dashboard or failed login can mean the wrong database was opened. Stop and check the path or volume before registering another account.
5. Run one demo, restart both services and confirm the new trace and original records remain.

### Native storage

Copy the entire stopped `data/` directory to a separate backup. From that backup copy the main `tracevouch.db`, every `tracevouch-<user-id>.db` and any SQLite sidecar files into the new installation’s empty database location. Preserve custom baselines separately and keep the new bundled demo files. If you set `TRACEVOUCH_DB`, copy its directory instead and set the new absolute path with the same database filename. Never overwrite an existing workspace.

### Compose storage

Before stopping the old project, use `docker compose ps -q tracevouch` and `docker inspect <container-id>` to find the volume mounted at `/app/data`. Stop with `docker compose stop`. Copy that volume to a backup and a separate candidate volume. For example, replace OLD_VOLUME with the actual name and use two unused volume names.

```sh
docker volume create tv021-backup
docker volume create tv030-candidate
docker run --rm -v OLD_VOLUME:/old:ro -v tv021-backup:/backup -v tv030-candidate:/new node:22-alpine sh -ec 'test -s /old/tracevouch.db && test -z "$(ls -A /backup)" && test -z "$(ls -A /new)" && cp -a /old/. /backup/ && cp -a /backup/. /new/ && chown 10001 /new'
```

Create a local `compose.override.yaml` in the new folder with the following contents. Bind the copied volume explicitly because a different folder can change the default Compose project name.

```yaml
volumes:
  tracevouch-data:
    external: true
    name: tv030-candidate
```

Use `docker compose -p tv030 -f docker-compose.yml -f compose.override.yaml up -d --build`. Keep the same project and file flags for subsequent commands.

### Rollback and rehearsal

Stop v0.3.3 and preserve its files separately. Restart the old native app with the untouched original databases and original key, or run `docker compose start` in the old Compose project. If restoring from backup, restore all databases together to an empty location. Never downgrade a migrated database in place. New records created after the backup remain in the candidate copy.

In a Git checkout with the v0.2.1 commit available, run `python scripts/check_upgrade.py` with the current dependencies. It uses temporary SQLite files and separate API processes for seeding, upgrade, restart and rollback.

## Verification

On Windows, run the following from the project root with both servers stopped.

```powershell
.\.venv\Scripts\python.exe -m ruff check .
npm.cmd --prefix frontend run lint
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/local_smoke.py --themes --edge
npm.cmd --prefix frontend run build:site
.\.venv\Scripts\python.exe scripts/check_website.py
```

The extended suite checks contrast, responsive layouts, reduced motion and Edge authentication. Omit `--edge` on machines without Edge. No separate axe-core installation is required.

In Bash, stop both services before testing. For native startup use Ctrl+C for Vite, then bring Uvicorn to the foreground with `fg` and press Ctrl+C. In the prepared environment run these checks.

```bash
make lint
make test
bash scripts/local_smoke_test.sh --themes --edge
npm --prefix frontend run build:site
python scripts/check_website.py
```

The smoke test uses temporary data and needs ports 8000 and 5173 free. Require exit code 0 and review every item in [CHECKLIST.md](CHECKLIST.md). To rebuild from a clean Git checkout run `make release`. Output goes to `build/`. When Docker is installed the release check creates and removes its own temporary Compose project and volumes.
