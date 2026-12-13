"""Fault library covering all five TwinGuard microgrid fault types."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from twinguard.sim.plant import Plant

FaultType = Literal[
    "line_fault",
    "breaker_failure",
    "pv_trip",
    "battery_derate",
    "grid_loss",
]

ALL_FAULT_TYPES: tuple[FaultType, ...] = (
    "line_fault",
    "breaker_failure",
    "pv_trip",
    "battery_derate",
    "grid_loss",
)


class FaultSpec(BaseModel):
    """Specification of a single fault event to inject into the plant."""

    model_config = ConfigDict(extra="forbid")

    fault_type: FaultType
    target_id: str
    severity: float = Field(default=1.0, ge=0.1, le=1.0)
    trigger_time_s: float = Field(default=10.0, ge=0.0)


def apply_fault_to_plant(plant: Plant, spec: FaultSpec) -> None:
    """Advance plant to trigger_time_s and inject the described fault."""
    delta_s = spec.trigger_time_s - plant.time_s
    if delta_s > 0.0:
        plant.advance(delta_s)

    if spec.fault_type == "line_fault":
        plant.inject_line_fault(spec.target_id)
    elif spec.fault_type == "breaker_failure":
        plant.inject_stuck_breaker(spec.target_id, open_first=True)
    elif spec.fault_type == "pv_trip":
        plant.inject_pv_trip(spec.target_id)
    elif spec.fault_type == "battery_derate":
        rating_factor = max(0.25, min(0.95, 1.0 - 0.5 * spec.severity))
        plant.inject_battery_derate(spec.target_id, rating_factor=rating_factor)
    elif spec.fault_type == "grid_loss":
        plant.inject_line_fault(spec.target_id)
    else:
        raise ValueError(f"Unsupported fault_type: {spec.fault_type!r}")
