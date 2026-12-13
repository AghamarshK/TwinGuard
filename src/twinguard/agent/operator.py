"""Simulated human operator model invoked during escalation with configurable delay."""

from pydantic import BaseModel, ConfigDict, Field


class OperatorResponse(BaseModel):
    """Outcome returned when the simulated human operator resolves an escalation."""

    model_config = ConfigDict(extra="forbid")

    delay_s: float = Field(ge=0.0)
    safe_hold_applied: bool = True
    message: str


class SimulatedOperator:
    """Models a human operator who takes operator_delay_s to intervene safely."""

    def __init__(self, delay_s: float = 60.0) -> None:
        self._delay_s = max(0.0, float(delay_s))

    @property
    def delay_s(self) -> float:
        """Configured operator response delay in seconds."""
        return self._delay_s

    def handle_escalation(self, reason: str) -> OperatorResponse:
        """Return an OperatorResponse logging safe-hold and response delay."""
        return OperatorResponse(
            delay_s=self._delay_s,
            safe_hold_applied=True,
            message=f"Operator intervened after {self._delay_s:.1f}s for reason={reason}.",
        )
