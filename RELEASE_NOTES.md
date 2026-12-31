# TraceVouch v0.3.3 — Trace limits and SDK verification

- The importer explains the 1 MiB file limit and the 100 KiB processed trace limit, including timestamps. Oversized traces now include guidance on reducing their size.
- The release check verifies the SDK name and version inside both archives alongside their SHA256 checksums.

## Verify and install the SDK

The SDK supports Python 3.10+ and requires HTTPX 0.27 or later. Download both SDK packages from the [v0.3.3 release](https://github.com/AkuNaru13/TraceVouch/releases/tag/v0.3.3) and save the published [SHA256SUMS](https://github.com/AkuNaru13/TraceVouch/releases/download/v0.3.3/SHA256SUMS) alongside them. This file is the authoritative checksum list for the published wheel and SDK source distribution. If either file fails verification, stop before installing.

```sh
sha256sum -c SHA256SUMS
python -m pip install ./tracevouch_sdk-0.3.3-py3-none-any.whl
python -c "from tracevouch_sdk import TraceVouchClient"
```

On Windows, compare `Get-FileHash -Algorithm SHA256 .\tracevouch_sdk-0.3.3*` with `Get-Content .\SHA256SUMS` before running the Python commands. To build from source, install `./tracevouch_sdk-0.3.3.tar.gz` instead of the wheel.
