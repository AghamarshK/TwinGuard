"""Actuation model simulating switch delays, stuck breakers, and inverter trips."""

import random

from pydantic import BaseModel, ConfigDict, Field


class ActuationConfig(BaseModel):
    """Parameters governing physical actuation delays and component failure rates."""

    model_config = ConfigDict(extra="forbid")

    switch_delay_s: float = Field(default=2.0, ge=0.0)
    dispatch_delay_s: float = Field(default=1.0, ge=0.0)
    shed_delay_s: float = Field(default=1.0, ge=0.0)
    stuck_breaker_prob: float = Field(default=0.0, ge=0.0, le=1.0)
    inverter_trip_prob: float = Field(default=0.0, ge=0.0, le=1.0)


class ActuationModel:
    """Seeded stochastic model for breaker delays, stuck switches, and inverter trips."""

    def __init__(self, config: ActuationConfig, seed: int) -> None:
        self._config = config
        self._rng = random.Random(seed)

    def command_delay_s(self, kind: str) -> float:
        """Return actuation delay in seconds for the given action kind."""
        if kind == "switch":
            return self._config.switch_delay_s
        if kind == "dispatch":
            return self._config.dispatch_delay_s
        if kind == "shed":
            return self._config.shed_delay_s
        return 0.0

    def switch_is_stuck(self, switch_id: str, forced_stuck: set[str]) -> bool:
        """Return True if the target switch fails to move (forced or stochastic)."""
        if switch_id in forced_stuck:
            return True
        if self._config.stuck_breaker_prob <= 0.0:
            return False
        return self._rng.random() < self._config.stuck_breaker_prob

    def inverter_trips(self, device_id: str, forced_tripped: set[str]) -> bool:
        """Return True if the target PV inverter trips on a dispatch command."""
        if device_id in forced_tripped:
            return True
        if self._config.inverter_trip_prob <= 0.0:
            return False
        return self._rng.random() < self._config.inverter_trip_prob

    def get_rng_state(self) -> tuple[object, ...]:
        """Return a serializable copy of the internal RNG state for snapshots."""
        return self._rng.getstate()

    def set_rng_state(self, state: tuple[object, ...]) -> None:
        """Restore the internal RNG state from a snapshot."""
        self._rng.setstate(state)
