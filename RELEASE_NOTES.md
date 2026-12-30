# TraceVouch v0.3.1 — SDK checksum verification

The v0.3.0 source ZIP included checksums from an earlier SDK build. The published v0.3.0 packages matched their [release manifest](https://github.com/AkuNaru13/TraceVouch/releases/download/v0.3.0/SHA256SUMS). If you use v0.3.0, verify against that file. You do not need to reinstall.

This patch replaces embedded hashes with a link to the manifest for each release. CI checks version numbers, package filenames and the checksum link. A new verification command checks both packages against the manifest before upload and after download.

No API changes, database migration or configuration changes are required when upgrading from v0.3.0.

## Verify and install the SDK

The SDK supports Python 3.10+ and requires HTTPX 0.27 or later. Download both SDK packages from the [v0.3.1 release](https://github.com/AkuNaru13/TraceVouch/releases/tag/v0.3.1) and save the published [SHA256SUMS](https://github.com/AkuNaru13/TraceVouch/releases/download/v0.3.1/SHA256SUMS) alongside them. This file is the authoritative checksum list for the published wheel and SDK source distribution. If either file fails verification, stop before installing.

```sh
sha256sum -c SHA256SUMS
python -m pip install ./tracevouch_sdk-0.3.1-py3-none-any.whl
python -c "from tracevouch_sdk import TraceVouchClient"
```

On Windows, compare `Get-FileHash -Algorithm SHA256 .\tracevouch_sdk-0.3.1*` with `Get-Content .\SHA256SUMS` before running the Python commands. To build from source, install `./tracevouch_sdk-0.3.1.tar.gz` instead of the wheel.
