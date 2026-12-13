"""Event and command outcome schemas for the SimPy microgrid plant."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from twinguard.schemas import Violation

EventKind = Literal[
    "fault_applied",
    "command_applied",
    "command_failed",
    "trace_updated",
]


class PlantEvent(BaseModel):
    """Timestamped record of a discrete event executed inside the plant."""

    model_config = ConfigDict(extra="forbid")

    time_s: float = Field(ge=0.0)
    kind: EventKind
    target_id: str
    details: dict[str, Any] = Field(default_factory=dict)


class CommandOutcome(BaseModel):
    """True ground-truth outcome of applying one Action to the plant."""

    model_config = ConfigDict(extra="forbid")

    applied: bool
    feasible: bool
    safe: bool
    delay_s: float = Field(ge=0.0)
    violations: list[Violation] = Field(default_factory=list)
    reason: str | None = None
