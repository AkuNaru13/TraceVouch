"""Named allowlists for non-sensitive Boolean tool results."""

import re
from dataclasses import dataclass

from .redaction import sensitive

_LABEL = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,39}")


@dataclass(frozen=True)
class CaptureProfile:
    name: str
    flags: tuple[str, ...]

    def __post_init__(self):
        if type(self.flags) is not tuple or not 1 <= len(self.flags) <= 12:
            raise ValueError("Specify a tuple of 1 to 12 Boolean field names")
        for label in (self.name, *self.flags):
            if (
                type(label) is not str
                or not _LABEL.fullmatch(label)
                or sensitive(label)
            ):
                raise ValueError("Use short public identifiers without sensitive terms")
        if len(set(self.flags)) != len(self.flags):
            raise ValueError("Capture fields must be unique")

    def snapshot(self, result):
        # Do not invoke custom mapping methods, conversions or truthiness.
        signals = {}
        if type(result) is dict:
            for key, value in result.copy().items():
                if type(key) is str and key in self.flags and type(value) is bool:
                    signals[key] = value
        return {
            "capture_profile": self.name,
            "signals": signals,
            "unavailable": [key for key in self.flags if key not in signals],
        }
