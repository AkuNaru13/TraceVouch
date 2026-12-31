# TraceVouch v0.3.2 — Review agent actions before saving

When you import a JSON trace, you can now read the tool calls in order before saving. Expand **View validated JSON** to inspect the underlying data. After you save, choose **Import another trace** to continue.

## Dashboard and scenario editor

- Match the dashboard preview to its highlighted row and scan verdicts by icon and label.
- Open **Revision history** and **Run history** from the scenario toolbar.
- On smaller screens, the editor keeps the save status and step count visible. The theme button no longer overlaps the TraceVouch name.

## Upgrading from v0.3.1

No database migration or configuration changes are required. The SDK version advances to 0.3.2 with no API or runtime changes.

## Verify and install the SDK

The SDK supports Python 3.10+ and requires HTTPX 0.27 or later. Download both SDK packages from the [v0.3.2 release](https://github.com/AkuNaru13/TraceVouch/releases/tag/v0.3.2) and save the published [SHA256SUMS](https://github.com/AkuNaru13/TraceVouch/releases/download/v0.3.2/SHA256SUMS) alongside them. This file is the authoritative checksum list for the published wheel and SDK source distribution. If either file fails verification, stop before installing.

```sh
sha256sum -c SHA256SUMS
python -m pip install ./tracevouch_sdk-0.3.2-py3-none-any.whl
python -c "from tracevouch_sdk import TraceVouchClient"
```

On Windows, compare `Get-FileHash -Algorithm SHA256 .\tracevouch_sdk-0.3.2*` with `Get-Content .\SHA256SUMS` before running the Python commands. To build from source, install `./tracevouch_sdk-0.3.2.tar.gz` instead of the wheel.
