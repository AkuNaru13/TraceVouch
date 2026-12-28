"""Shared structured-data policy. Keep this module dependency-free."""

import json
import re
import unicodedata

MASK = "[REDACTED]"
_SENSITIVE = re.compile(
    "apikey|password|passwd|passphrase|secret|token|authorization|credential|cookie|session|privatekey|accesskey"
)


def sensitive(key):
    if not isinstance(key, str):
        return False
    normalized = unicodedata.normalize("NFKC", key).casefold()
    return bool(_SENSITIVE.search(re.sub("[^a-z0-9]", "", normalized)))


def _embedded_secret(text):
    # Mask the entire encoded document so equality cannot certify hidden data.
    try:
        parsed = json.loads(text)
        return redact_secrets(parsed) != parsed
    except json.JSONDecodeError:
        return False
    except (ValueError, RecursionError):
        return True


def _headers(key):
    return isinstance(key, str) and re.sub("[^a-z]", "", key.casefold()).endswith(
        "headers"
    )


def _redact_field(key, value):
    if _headers(key) and isinstance(value, (list, tuple)):
        return [
            [pair[0], MASK]
            if isinstance(pair, (list, tuple)) and len(pair) == 2 and sensitive(pair[0])
            else redact_secrets(pair)
            for pair in value
        ]
    return redact_secrets(value)


def redact_secrets(value):
    if isinstance(value, dict):
        # HTTP exporters often encode headers as {name, value} or {key, value}.
        paired = any(
            isinstance(k, str) and k.casefold() in ("name", "key") and sensitive(v)
            for k, v in value.items()
        )
        return {
            k: MASK
            if sensitive(k)
            or (paired and isinstance(k, str) and k.casefold() in ("value", "values"))
            else _redact_field(k, v)
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact_secrets(v) for v in value]
    if (
        isinstance(value, str)
        and value.lstrip().startswith(("{", "["))
        and value != MASK
        and _embedded_secret(value)
    ):
        return MASK
    return value


def redact_rules(rules):
    clean = redact_secrets(rules)
    for rule in clean:
        if not isinstance(rule, dict):
            continue
        for path in (rule.get("path"), rule.get("field")):
            if not isinstance(path, str):
                continue
            parts = re.sub(r"\[([0-9]+)\]", r".\1", path).split(".")
            for key in ("value", "expected"):
                if key not in rule:
                    continue
                value = rule[key]
                if sensitive(path):
                    rule[key] = MASK
                elif _headers(parts[-1]):
                    rule[key] = _redact_field("headers", value)
                elif len(parts) > 1 and parts[-1].isdecimal() and _headers(parts[-2]):
                    rule[key] = _redact_field("headers", [value])[0]
    return clean
