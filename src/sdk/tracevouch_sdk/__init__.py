# SPDX-License-Identifier: MIT
# Copyright (c) 2026 AkuNaru13

"""Keep CSV helpers usable in the API image without HTTPX installed."""

from .capture import CaptureProfile

__all__ = ["CaptureProfile", "TraceVouchClient"]


def __getattr__(name):
    if name == "TraceVouchClient":
        from .client import TraceVouchClient

        return TraceVouchClient
    raise AttributeError(name)
