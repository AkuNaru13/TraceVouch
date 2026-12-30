"""Check release notes and, when supplied, the exact SDK upload directory."""

import argparse
import hashlib
import json
import re
from pathlib import Path

import tomllib

ROOT = Path(__file__).resolve().parents[1]


def check(notes: str, version: str, assets: Path | None = None) -> None:
    base = f"tracevouch_sdk-{version}"
    names = {f"{base}-py3-none-any.whl", f"{base}.tar.gz"}
    url = f"https://github.com/AkuNaru13/TraceVouch/releases/download/v{version}/SHA256SUMS"
    if re.search(r"\b[0-9a-fA-F]{64}\b", notes):
        raise ValueError(
            "Remove inline checksums. Link to the published SHA256SUMS instead."
        )
    if not notes.startswith(f"# TraceVouch v{version} ") or f"]({url})" not in notes:
        raise ValueError(f"Check release title and link to {url}")
    if set(re.findall(r"tracevouch_sdk-[\w.+-]+\.(?:whl|tar\.gz)", notes)) != names:
        raise ValueError(f"Expected SDK filenames: {sorted(names)}")
    if assets is None:
        return
    expected = set()
    for name in names:
        with (assets / name).open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        expected.add(f"{digest}  {name}")
    lines = (assets / "SHA256SUMS").read_text(encoding="ascii").splitlines()
    if len(lines) != len(names) or set(lines) != expected:
        raise ValueError("SHA256SUMS must match both SDK files exactly, once each.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("assets", type=Path, nargs="?")
    args = parser.parse_args()
    version = tomllib.loads((ROOT / "src/sdk/pyproject.toml").read_text())["project"][
        "version"
    ]
    frontend = json.loads((ROOT / "frontend/package.json").read_text())["version"]
    backend = (ROOT / "src/tracevouch/__init__.py").read_text()
    if frontend != version or f'__version__ = "{version}"' not in backend.splitlines():
        raise ValueError("API, frontend and SDK versions must match")
    check((ROOT / "RELEASE_NOTES.md").read_text(encoding="utf-8"), version, args.assets)
    print(f"Release notes and versions verified for v{version}")
    if args.assets:
        print("Both SDK checksums verified")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as error:
        raise SystemExit(str(error)) from error
