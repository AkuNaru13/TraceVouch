import hashlib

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


def test_manifest_requires_both_original_packages_once(tmp_path):
    lines = []
    for name in FILES:
        data = name.encode()
        (tmp_path / name).write_bytes(data)
        lines.append(f"{hashlib.sha256(data).hexdigest()}  {name}\n")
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
