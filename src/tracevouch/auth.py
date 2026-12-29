import os
from secrets import compare_digest
from typing import Annotated

from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader


def configured_token():
    value = os.getenv("API_TOKEN", "")
    return (
        value
        if len(value) >= 32
        and value.isascii()
        and value.isprintable()
        and not any(c.isspace() for c in value)
        else None
    )


API_TOKEN = configured_token()
header = APIKeyHeader(name="X-API-KEY", auto_error=False)


async def verify_api_key(key: Annotated[str | None, Security(header)]) -> None:
    if not API_TOKEN:
        raise HTTPException(
            503, "Configure a private API_TOKEN of at least 32 characters"
        )
    if not key or not compare_digest(key.encode(), API_TOKEN.encode()):
        raise HTTPException(401, "Invalid API key")
