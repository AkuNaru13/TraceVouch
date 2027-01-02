# TraceVouch v0.3.5 — Trace copies and SDK installation checks

- Duplicate imports revalidate before saving and preserve the preview on failure. Copy IDs fit within the original trace size.
- SDK checks require package code and license files. CI installs both distributions in separate environments.

## Verify and install the SDK

The SDK supports Python 3.10+ and requires HTTPX 0.27 or later. Once v0.3.5 is published, download both SDK packages from the [v0.3.5 release](https://github.com/AkuNaru13/TraceVouch/releases/tag/v0.3.5) and save the published [SHA256SUMS](https://github.com/AkuNaru13/TraceVouch/releases/download/v0.3.5/SHA256SUMS) alongside them. This file is the authoritative checksum list for the published wheel and SDK source distribution. If either file fails verification, stop before installing.

```sh
sha256sum -c SHA256SUMS
python -m pip install ./tracevouch_sdk-0.3.5-py3-none-any.whl
python -c "from tracevouch_sdk import TraceVouchClient"
```

On Windows, compare `Get-FileHash -Algorithm SHA256 .\tracevouch_sdk-0.3.5*` with `Get-Content .\SHA256SUMS` before running the Python commands. To build from source, install `./tracevouch_sdk-0.3.5.tar.gz` instead of the wheel.
