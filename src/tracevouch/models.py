from typing import Literal
from uuid import uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    ValidationInfo,
    model_validator,
)

from src.sdk.tracevouch_sdk.redaction import MASK, redact_secrets

__all__ = ["MASK", "Model", "Step", "Trace", "TraceResult", "redact_secrets"]


class Model(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


class Step(Model):
    id: str = Field(min_length=1, max_length=128)
    agent_name: str
    action: JsonValue
    observation: JsonValue
    error: str | None = None


class Trace(Model):
    id: str = Field(default_factory=lambda: uuid4().hex, pattern=r"^[a-zA-Z0-9_-]{1,100}$")
    name: str
    steps: list[Step]
    final_response: JsonValue
    metadata: dict[str, JsonValue] = Field(default_factory=dict)
    allow_empty: bool = Field(default=False, exclude=True)

    @model_validator(mode="after")
    def validate_steps(self, info: ValidationInfo):
        if not self.steps and not (
            self.allow_empty or (info.context or {}).get("allow_empty")
        ):
            raise ValueError("Empty trace")
        if len({s.id for s in self.steps}) != len(self.steps):
            raise ValueError("Duplicate step ID")
        return self


class TraceResult(Model):
    reason: str | None = None
    guidance: str | None = None
    verdict: Literal["pass", "fail", "unknown"]
    results: list[dict]
    evidence: JsonValue
