"""Shared validation for recorded model calls. Rates are USD per million tokens."""

from decimal import Decimal

MAX_COUNT = 1_000_000_000


def rate(value):
    if type(value) not in (int, float):
        raise ValueError("Rates must be numbers")
    price = Decimal(str(value))
    if (
        not price.is_finite()
        or not 0 <= price <= 1_000_000
        or price.as_tuple().exponent < -6
    ):
        raise ValueError(
            "Use nonnegative rates up to 1000000 with at most six decimal places"
        )
    return price


def record_call(span, call):
    """Keep valid provider counts without inventing missing measurements."""
    for key in ("input_count", "output_count"):
        count = call.get(key)
        if type(count) is not int or not 0 <= count <= MAX_COUNT:
            call.pop(key, None)
    if "input_count" in call and "output_count" in call:
        span.setdefault("model_calls", []).append(call)
    else:
        span["partial_usage"] = True
        span.setdefault("partial_calls", []).append(call)


def cost(call, *, partial=False):
    """Return the precise dollar subtotal, or None if rates were not supplied."""
    counts = {"input_count", "output_count"}
    required = {"model"} | counts
    if partial and isinstance(call, dict):
        if counts <= call.keys():
            raise ValueError("Complete counts belong in model_calls")
        required = {"model"} | (counts & call.keys())
    prices = {"input_per_million", "output_per_million"}
    if not isinstance(call, dict) or set(call) not in (required, required | prices):
        raise ValueError(
            "Supply model, input and output counts and either both rates or neither"
        )
    model = call["model"]
    if not isinstance(model, str) or not model.strip() or len(model) > 128:
        raise ValueError("Use a model name of 1 to 128 characters")
    for key in ("input_count", "output_count"):
        if key in call and (
            type(call[key]) is not int or not 0 <= call[key] <= MAX_COUNT
        ):
            raise ValueError("Token counts must be integers between 0 and 1000000000")
    if "input_per_million" not in call:
        return None
    return (
        call.get("input_count", 0) * rate(call["input_per_million"])
        + call.get("output_count", 0) * rate(call["output_per_million"])
    ) / 1_000_000
