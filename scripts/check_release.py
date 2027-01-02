"""Check release notes and, when supplied, the exact SDK upload directory."""

import argparse
import hashlib
import json
import re
import tarfile
import zipfile
from email.parser import BytesParser
from pathlib import Path

import tomllib

ROOT = Path(__file__).resolve().parents[1]


MODULES = ("tracevouch_sdk/__init__.py", "tracevouch_sdk/client.py")


def require_files(files, required):
    for name in required:
        if len(files.get(name, [])) != 1 or files[name][0] <= 0:
            raise ValueError(f"Missing, empty or duplicate SDK file: {name}")


def check_metadata(path: Path, version: str) -> None:
    try:
        if path.suffix == ".whl":
            with zipfile.ZipFile(path) as wheel:
                names = [
                    n for n in wheel.namelist() if n.endswith(".dist-info/METADATA")
                ]
                if names != [f"tracevouch_sdk-{version}.dist-info/METADATA"]:
                    raise ValueError(f"{path.name}: unexpected wheel metadata path")
                files = {}
                for item in wheel.infolist():
                    files.setdefault(item.filename, []).append(item.file_size)
                require_files(
                    files,
                    (*MODULES, f"tracevouch_sdk-{version}.dist-info/licenses/LICENSE"),
                )
                raw = wheel.read(names[0])
        else:
            with tarfile.open(path, "r:gz") as archive:
                members = [
                    m
                    for m in archive
                    if m.name.count("/") == 1 and m.name.endswith("/PKG-INFO")
                ]
                if len(members) != 1 or not members[0].isfile():
                    raise ValueError(f"{path.name}: expected one top-level PKG-INFO")
                root = members[0].name.split("/")[0] + "/"
                files = {}
                for item in archive.getmembers():
                    if item.name.startswith(root):
                        files.setdefault(item.name[len(root) :], []).append(
                            item.size if item.isfile() else 0
                        )
                require_files(files, (*MODULES, "LICENSE", "pyproject.toml"))
                raw = archive.extractfile(members[0]).read()
    except (zipfile.BadZipFile, tarfile.TarError, EOFError) as exc:
        raise ValueError(f"{path.name}: invalid SDK archive") from exc
    metadata = BytesParser().parsebytes(raw, headersonly=True)
    names = metadata.get_all("Name", [])
    if (
        len(names) != 1
        or re.sub(r"[-_.]+", "-", names[0].lower()) != "tracevouch-sdk"
        or metadata.get_all("Version") != [version]
    ):
        raise ValueError(f"{path.name}: expected tracevouch-sdk version {version}")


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

    for name in names:
        check_metadata(assets / name, version)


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
        print("Both SDK checksums and package metadata verified")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as error:
        raise SystemExit(str(error)) from error
