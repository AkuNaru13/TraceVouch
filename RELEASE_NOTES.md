# TraceVouch v0.3.4 — Repeatable imports and verified SDK builds

- The pricing page distinguishes free GitHub installation from proposed Solo and Team hosting plans. Neither hosted plan is available for purchase.
- If an imported trace ID already exists, choose **Import as new trace** to save a separate copy without overwriting the original.
- The daily trial now follows the email and publishing examples. The README includes a dashboard preview and walkthrough.
- CI builds the SDK source archive and wheel and checks their metadata and checksums. Updated GitHub Actions across both workflows.

## Verify and install the SDK

The SDK supports Python 3.10+ and requires HTTPX 0.27 or later. Once v0.3.4 is published, download both SDK packages from the [v0.3.4 release](https://github.com/AkuNaru13/TraceVouch/releases/tag/v0.3.4) and save the published [SHA256SUMS](https://github.com/AkuNaru13/TraceVouch/releases/download/v0.3.4/SHA256SUMS) alongside them. This file is the authoritative checksum list for the published wheel and SDK source distribution. If either file fails verification, stop before installing.

```sh
sha256sum -c SHA256SUMS
python -m pip install ./tracevouch_sdk-0.3.4-py3-none-any.whl
python -c "from tracevouch_sdk import TraceVouchClient"
```

On Windows, compare `Get-FileHash -Algorithm SHA256 .\tracevouch_sdk-0.3.4*` with `Get-Content .\SHA256SUMS` before running the Python commands. To build from source, install `./tracevouch_sdk-0.3.4.tar.gz` instead of the wheel.
