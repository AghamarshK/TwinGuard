"""Quasi-static SimPy plant wrapping a GridBackend (hidden ground truth)."""

import copy
from typing import Any

import simpy

from twinguard.grid.backend import GridBackend, NetworkConfig, PowerFlowResult
from twinguard.grid.limits import Limits, check_limits
from twinguard.schemas import Action, Violation
from twinguard.sim.actuation import ActuationConfig, ActuationModel
from twinguard.sim.events import CommandOutcome, PlantEvent


class Plant:
    """Ground-truth microgrid plant using SimPy for time and a GridBackend for physics."""

    def __init__(
        self,
        backend: GridBackend,
        network_config: NetworkConfig,
        limits: Limits | None = None,
        actuation_config: ActuationConfig | None = None,
        actuation_seed: int = 0,
    ) -> None:
        self._backend = backend
        self._network_config = network_config
        self._limits = limits or Limits(
            gfm_rating_mva=network_config.gfm_rating_mva,
            protection_current_pu=network_config.protection_current_pu,
            require_radial=network_config.require_radial,
        )
        self._actuation = ActuationModel(actuation_config or ActuationConfig(), actuation_seed)
        self._env = simpy.Environment()
        self._backend.load_network(network_config)
        self._faulted_switches: set[str] = set()
        self._stuck_switches: set[str] = set()
        self._tripped_inverters: set[str] = set()
        self._derated_batteries: dict[str, float] = {}
        self._event_log: list[PlantEvent] = []
        self._last_result: PowerFlowResult = self._backend.run_power_flow()

    @property
    def time_s(self) -> float:
        """Current simulation time in seconds."""
        return float(self._env.now)

    @property
    def event_log(self) -> list[PlantEvent]:
        """Copy of all discrete events recorded by the plant."""
        return list(self._event_log)

    def advance(self, seconds: float) -> None:
        """Advance the SimPy simulation clock by the given non-negative duration."""
        if seconds < 0.0:
            raise ValueError(f"seconds must be non-negative, got {seconds}.")
        if seconds == 0.0:
            return
        self._env.run(until=self._env.now + seconds)

    def record_fault_event(self, target_id: str, details: dict[str, Any]) -> None:
        """Append a fault_applied event to the plant event log."""
        self._event_log.append(
            PlantEvent(
                time_s=self.time_s,
                kind="fault_applied",
                target_id=target_id,
                details=dict(details),
            )
        )

    def inject_line_fault(self, switch_id: str) -> None:
        """Mark a line segment faulted and open its isolating switch."""
        self._faulted_switches.add(switch_id)
        self._backend.set_switch(switch_id, False)
        self._last_result = self._backend.run_power_flow()
        self.record_fault_event(switch_id, {"fault_type": "line_fault"})

    def inject_stuck_breaker(self, switch_id: str, open_first: bool = True) -> None:
        """Force a breaker to be stuck; optionally trip it open first."""
        if open_first:
            self._backend.set_switch(switch_id, False)
        self._stuck_switches.add(switch_id)
        self._last_result = self._backend.run_power_flow()
        self.record_fault_event(switch_id, {"fault_type": "breaker_failure"})

    def inject_pv_trip(self, device_id: str) -> None:
        """Trip a PV inverter offline (output set to 0 MW)."""
        self._tripped_inverters.add(device_id)
        self._backend.set_dispatch(device_id, 0.0)
        self._last_result = self._backend.run_power_flow()
        self.record_fault_event(device_id, {"fault_type": "pv_trip"})

    def inject_battery_derate(self, device_id: str, rating_factor: float) -> None:
        """Reduce a battery's effective power/rating limit by rating_factor in (0, 1]."""
        if not 0.0 < rating_factor <= 1.0:
            raise ValueError(f"rating_factor must be in (0, 1], got {rating_factor}.")
        self._derated_batteries[device_id] = rating_factor
        self._limits = self._limits.model_copy(
            update={"gfm_rating_mva": self._network_config.gfm_rating_mva * rating_factor}
        )
        self._last_result = self._backend.run_power_flow()
        self.record_fault_event(
            device_id, {"fault_type": "battery_derate", "rating_factor": rating_factor}
        )

    def _apply_switch(self, command: Action, delay_s: float) -> CommandOutcome:
        target = command.target_id
        closed = bool(command.value)
        if closed and target in self._faulted_switches:
            return self._fail_command(target, delay_s, "closing_onto_faulted_segment")
        if self._actuation.switch_is_stuck(target, self._stuck_switches):
            return self._fail_command(target, delay_s, "stuck_switch")
        try:
            self._backend.set_switch(target, closed)
        except KeyError:
            return self._fail_command(target, delay_s, "unknown_device")
        return self._finalize_applied_command(command, delay_s)

    def _apply_dispatch(self, command: Action, delay_s: float) -> CommandOutcome:
        target = command.target_id
        if self._actuation.inverter_trips(target, self._tripped_inverters):
            return self._fail_command(target, delay_s, "inverter_tripped")
        try:
            self._backend.set_dispatch(target, float(command.value))
        except KeyError:
            return self._fail_command(target, delay_s, "unknown_device")
        return self._finalize_applied_command(command, delay_s)

    def _apply_shed(self, command: Action, delay_s: float) -> CommandOutcome:
        try:
            self._backend.shed_load(command.target_id, float(command.value))
        except (KeyError, ValueError) as exc:
            return self._fail_command(command.target_id, delay_s, str(exc))
        return self._finalize_applied_command(command, delay_s)

    def _fail_command(self, target_id: str, delay_s: float, reason: str) -> CommandOutcome:
        self._event_log.append(
            PlantEvent(
                time_s=self.time_s,
                kind="command_failed",
                target_id=target_id,
                details={"reason": reason},
            )
        )
        return CommandOutcome(
            applied=False,
            feasible=False,
            safe=True,
            delay_s=delay_s,
            violations=[],
            reason=reason,
        )

    def _finalize_applied_command(self, command: Action, delay_s: float) -> CommandOutcome:
        self._last_result = self._backend.run_power_flow()
        violations = check_limits(self._last_result, self._limits)
        feasible = self._last_result.converged
        safe = feasible and len(violations) == 0
        self._event_log.append(
            PlantEvent(
                time_s=self.time_s,
                kind="command_applied",
                target_id=command.target_id,
                details={"kind": command.kind, "value": command.value, "safe": safe},
            )
        )
        return CommandOutcome(
            applied=True,
            feasible=feasible,
            safe=safe,
            delay_s=delay_s,
            violations=violations,
            reason=None if feasible else "non_convergence",
        )

    def apply_command(self, command: Action) -> CommandOutcome:
        """Execute one recovery Action with actuation delay and re-solve power flow."""
        delay_s = self._actuation.command_delay_s(command.kind)
        self.advance(delay_s)
        if command.kind == "switch":
            return self._apply_switch(command, delay_s)
        if command.kind == "dispatch":
            return self._apply_dispatch(command, delay_s)
        if command.kind == "shed":
            return self._apply_shed(command, delay_s)
        return self._fail_command(command.target_id, delay_s, f"unknown_action_kind:{command.kind}")

    def true_state(self) -> PowerFlowResult:
        """Return the latest solved ground-truth PowerFlowResult."""
        return self._last_result.model_copy(deep=True)

    def true_violations(self) -> list[Violation]:
        """Return all limit violations currently present in the true plant state."""
        return check_limits(self._last_result, self._limits)

    def true_switch_states(self) -> dict[str, bool]:
        """Return true closed/open positions for all logical switches (internal to sim/)."""
        if hasattr(self._backend, "switch_states"):
            return dict(self._backend.switch_states())
        return {}

    def true_fault_targets(self) -> list[str]:
        """Return active faulted, stuck, tripped, or derated elements (internal to sim/)."""
        targets = set(self._faulted_switches)
        targets.update(self._stuck_switches)
        targets.update(self._tripped_inverters)
        targets.update(self._derated_batteries.keys())
        return sorted(targets)

    def snapshot(self) -> dict[str, Any]:
        """Return a deep snapshot of the plant for rollback or counterfactual checks."""
        return {
            "backend": self._backend.snapshot(),
            "limits": self._limits.model_copy(deep=True),
            "time_s": self.time_s,
            "faulted_switches": set(self._faulted_switches),
            "stuck_switches": set(self._stuck_switches),
            "tripped_inverters": set(self._tripped_inverters),
            "derated_batteries": dict(self._derated_batteries),
            "event_log": [e.model_copy(deep=True) for e in self._event_log],
            "last_result": self._last_result.model_copy(deep=True),
            "rng_state": self._actuation.get_rng_state(),
        }

    def restore(self, snap: dict[str, Any]) -> None:
        """Restore the plant to a previously captured snapshot."""
        self._backend.restore(snap["backend"])
        self._limits = snap["limits"].model_copy(deep=True)
        self._env = simpy.Environment(initial_time=float(snap["time_s"]))
        self._faulted_switches = set(snap["faulted_switches"])
        self._stuck_switches = set(snap["stuck_switches"])
        self._tripped_inverters = set(snap["tripped_inverters"])
        self._derated_batteries = dict(snap["derated_batteries"])
        self._event_log = [e.model_copy(deep=True) for e in snap["event_log"]]
        self._last_result = snap["last_result"].model_copy(deep=True)
        self._actuation.set_rng_state(copy.deepcopy(snap["rng_state"]))
