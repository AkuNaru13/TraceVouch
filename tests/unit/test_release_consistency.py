import hashlib
import io
import tarfile
import zipfile

import pytest

from scripts.check_release import check

VERSION = "1.2.3"
FILES = ["tracevouch_sdk-1.2.3-py3-none-any.whl", "tracevouch_sdk-1.2.3.tar.gz"]
NOTES = """# TraceVouch v1.2.3 example
[SHA256SUMS](https://github.com/AkuNaru13/TraceVouch/releases/download/v1.2.3/SHA256SUMS)
""" + " ".join(FILES)


@pytest.mark.parametrize(
    "bad",
    [
        NOTES + " " + "a" * 64,
        NOTES.replace("/v1.2.3/", "/v1.2.2/"),
        NOTES.replace("sdk-1.2.3", "sdk-1.2.2"),
        NOTES.replace("# TraceVouch v1.2.3", "# TraceVouch v1.2.2"),
    ],
)
def test_stale_release_notes(bad):
    with pytest.raises(ValueError):
        check(bad, VERSION)


def packages(tmp_path, bad_index=None, field=None, omit=None):
    lines = []
    for i, name in enumerate(FILES):
        path = tmp_path / name
        data = b"Name: tracevouch-sdk\nVersion: 1.2.3\n"
        if i == bad_index:
            data = data.replace(field, b"other")
        files = ["tracevouch_sdk/client.py", "tracevouch_sdk/__init__.py", "LICENSE"]
        if i == 0:
            with zipfile.ZipFile(path, "w") as wheel:
                wheel.writestr("tracevouch_sdk-1.2.3.dist-info/METADATA", data)
                for file in files:
                    if omit not in ((i, file), (i, "*")):
                        wheel.writestr(
                            "tracevouch_sdk-1.2.3.dist-info/licenses/LICENSE"
                            if file == "LICENSE"
                            else file,
                            b"content",
                        )
        else:
            with tarfile.open(path, "w:gz") as archive:
                info = tarfile.TarInfo("tracevouch_sdk-1.2.3/PKG-INFO")
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
                for file in [*files, "pyproject.toml"]:
                    if omit not in ((i, file), (i, "*")):
                        entry = tarfile.TarInfo("tracevouch_sdk-1.2.3/" + file)
                        entry.size = 7
                        archive.addfile(entry, io.BytesIO(b"content"))
        data = path.read_bytes()
        lines.append(f"{hashlib.sha256(data).hexdigest()}  {name}\n")
    return lines


@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("field", [b"tracevouch-sdk", b"1.2.3"])
def test_wrong_metadata_with_matching_checksums(tmp_path, index, field):
    (tmp_path / "SHA256SUMS").write_text("".join(packages(tmp_path, index, field)))
    with pytest.raises(ValueError, match="expected tracevouch-sdk version"):
        check(NOTES, VERSION, tmp_path)


@pytest.mark.parametrize("index", [0, 1])
def test_mislabeled_archive_rejected_even_with_fresh_manifest(tmp_path, index):
    lines = packages(tmp_path)
    data = (tmp_path / FILES[1 - index]).read_bytes()
    name = FILES[index]
    (tmp_path / name).write_bytes(data)
    lines[index] = f"{hashlib.sha256(data).hexdigest()}  {name}\n"
    (tmp_path / "SHA256SUMS").write_text("".join(lines))
    with pytest.raises(ValueError, match="invalid SDK archive"):
        check(NOTES, VERSION, tmp_path)


@pytest.mark.parametrize(
    "omit",
    [
        (i, f)
        for i in (0, 1)
        for f in (
            "*",
            "tracevouch_sdk/client.py",
            "tracevouch_sdk/__init__.py",
            "LICENSE",
        )
    ]
    + [(1, "pyproject.toml")],
)
def test_incomplete_package_rejected(tmp_path, omit):
    (tmp_path / "SHA256SUMS").write_text("".join(packages(tmp_path, omit=omit)))
    with pytest.raises(ValueError, match="SDK file"):
        check(NOTES, VERSION, tmp_path)


def test_manifest_requires_both_original_packages_once(tmp_path):
    lines = packages(tmp_path)
    manifest = tmp_path / "SHA256SUMS"
    for invalid in (lines[:1], lines * 2, lines + ["unexpected"]):
        manifest.write_text("".join(invalid))
        with pytest.raises(ValueError):
            check(NOTES, VERSION, tmp_path)
    manifest.write_text("".join(reversed(lines)))
    check(NOTES, VERSION, tmp_path)
    (tmp_path / FILES[0]).write_bytes(b"rebuilt")
    with pytest.raises(ValueError):
        check(NOTES, VERSION, tmp_path)
