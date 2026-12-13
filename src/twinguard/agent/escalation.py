"""Escalation record schema and safe-hold helper."""

from pydantic import BaseModel, ConfigDict, Field

from twinguard.schemas import EscalationReason


class EscalationRecord(BaseModel):
    """Structured record logged whenever the agent escalates to a human operator."""

    model_config = ConfigDict(extra="forbid")

    reason: EscalationReason
    time_s: float = Field(ge=0.0)
    operator_delay_s: float = Field(ge=0.0)
    details: str
