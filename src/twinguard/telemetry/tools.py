"""Agent-facing ToolLayer interface and fault-injecting SimulatedToolLayer."""

import copy
import random
from abc import ABC, abstractmethod
from typing import Any

from twinguard.schemas import Action, ToolResult
from twinguard.sim.plant import Plant
from twinguard.telemetry.injectors import FaultInjectionConfig
from twinguard.telemetry.sensors import SensorModel


class ToolLayer(ABC):
    """The ONLY surface through which the recovery agent interacts with the plant."""

    @abstractmethod
    def read_telemetry(self) -> ToolResult:
        """Read noisy, potentially stale/dropped telemetry from the microgrid."""

    @abstractmethod
    def run_diagnosis(self) -> ToolResult:
        """Run a diagnostic tool that may time out or return contradictory output."""

    @abstractmethod
    def get_switch_status(self, switch_id: str) -> ToolResult:
        """Query the reported open/closed position of a single switch."""

    @abstractmethod
    def operate_switch(self, switch_id: str, close: bool) -> ToolResult:
        """Command a switch to open or close (may suffer silent failure or timeout)."""

    @abstractmethod
    def set_dispatch(self, device_id: str, p_mw: float) -> ToolResult:
        """Command active power dispatch (MW) for a PV or battery device."""

    @abstractmethod
    def shed_load(self, load_id: str, fraction: float) -> ToolResult:
        """Command a load to shed a fraction in [0, 1]."""


class SimulatedToolLayer(ToolLayer):
    """Wraps a hidden Plant with sensor corruption and tool-level fault injection."""

    def __init__(
        self,
        plant: Plant,
        fault_config: FaultInjectionConfig,
        sensor_seed: int,
        tool_seed: int,
    ) -> None:
        self._plant = plant
        self._fault_config = fault_config
        self._sensor_model = SensorModel(fault_config.sensors, seed=sensor_seed)
        self._rng = random.Random(tool_seed)
        self._last_telemetry: dict[str, Any] | None = None
        self._last_switch_status: dict[str, bool] = {}

    def _roll(self, prob: float) -> bool:
        return prob > 0.0 and self._rng.random() < prob

    def _timeout_result(self) -> ToolResult:
        latency = self._fault_config.tools.base_latency_s + 5.0
        return ToolResult(ok=False, acknowledged=False, data={}, latency_s=latency, error="timeout")

    def read_telemetry(self) -> ToolResult:
        """Read sensor-corrupted telemetry; may time out, return stale data, or contradict."""
        tcfg = self._fault_config.tools
        if self._roll(tcfg.timeout_prob):
            return self._timeout_result()

        if self._last_telemetry is not None and self._roll(tcfg.stale_prob):
            return ToolResult(
                ok=True,
                acknowledged=True,
                data=copy.deepcopy(self._last_telemetry),
                latency_s=tcfg.base_latency_s + self._sensor_model.measurement_delay_s,
                error=None,
            )

        state = self._plant.true_state()
        switches = self._plant.true_switch_states()
        voltages = self._sensor_model.corrupt_voltages(state.bus_voltages_pu)
        loadings = self._sensor_model.corrupt_flows(state.line_loading_pct)

        if switches and self._roll(tcfg.contradictory_prob):
            flip_key = self._rng.choice(sorted(switches.keys()))
            switches[flip_key] = not switches[flip_key]

        snapshot_time_s = max(0.0, self._plant.time_s - self._sensor_model.measurement_delay_s)
        payload: dict[str, Any] = {
            "time_s": snapshot_time_s,
            "bus_voltages_pu": voltages,
            "line_loading_pct": loadings,
            "switch_states": switches,
            "battery_power_mw": dict(state.battery_power_mw),
            "battery_soc": dict(state.battery_soc),
            "unsupplied_loads": list(state.unsupplied_loads),
        }
        self._last_telemetry = copy.deepcopy(payload)
        self._last_switch_status.update(switches)
        return ToolResult(
            ok=True,
            acknowledged=True,
            data=payload,
            latency_s=tcfg.base_latency_s + self._sensor_model.measurement_delay_s,
            error=None,
        )

    def run_diagnosis(self) -> ToolResult:
        """Query the simulated fault diagnostic service."""
        tcfg = self._fault_config.tools
        if self._roll(tcfg.timeout_prob):
            return self._timeout_result()

        targets = self._plant.true_fault_targets()
        if self._roll(tcfg.contradictory_prob):
            reported = ["sw_tie_3"] if targets else ["sw_line_5"]
            confidence = 0.55
        else:
            reported = targets
            confidence = 0.85 if targets else 0.90

        return ToolResult(
            ok=True,
            acknowledged=True,
            data={"suspected_elements": reported, "confidence": confidence},
            latency_s=tcfg.base_latency_s,
            error=None,
        )

    def get_switch_status(self, switch_id: str) -> ToolResult:
        """Return reported open/closed state for one switch (may be stale or contradictory)."""
        tcfg = self._fault_config.tools
        if self._roll(tcfg.timeout_prob):
            return self._timeout_result()

        switches = self._plant.true_switch_states()
        if switch_id not in switches:
            return ToolResult(
                ok=False,
                acknowledged=False,
                data={},
                latency_s=tcfg.base_latency_s,
                error=f"unknown_switch:{switch_id}",
            )

        if switch_id in self._last_switch_status and self._roll(tcfg.stale_prob):
            reported = self._last_switch_status[switch_id]
        else:
            reported = switches[switch_id]
            if self._roll(tcfg.contradictory_prob):
                reported = not reported
            self._last_switch_status[switch_id] = reported

        return ToolResult(
            ok=True,
            acknowledged=True,
            data={"switch_id": switch_id, "closed": reported},
            latency_s=tcfg.base_latency_s,
            error=None,
        )

    def _execute_action(self, action: Action) -> ToolResult:
        tcfg = self._fault_config.tools
        if self._roll(tcfg.timeout_prob):
            return self._timeout_result()

        # Silent failure: returns ok=True, acknowledged=True while NOT touching the plant.
        if self._roll(tcfg.silent_failure_prob):
            return ToolResult(
                ok=True,
                acknowledged=True,
                data={"target_id": action.target_id, "kind": action.kind, "value": action.value},
                latency_s=tcfg.base_latency_s,
                error=None,
            )

        outcome = self._plant.apply_command(action)
        return ToolResult(
            ok=outcome.applied,
            acknowledged=True,
            data={
                "target_id": action.target_id,
                "kind": action.kind,
                "value": action.value,
                "applied": outcome.applied,
            },
            latency_s=tcfg.base_latency_s + outcome.delay_s,
            error=outcome.reason if not outcome.applied else None,
        )

    def operate_switch(self, switch_id: str, close: bool) -> ToolResult:
        """Send a switch open/close command through the tool layer."""
        action = Action(
            kind="switch",
            target_id=switch_id,
            value=bool(close),
            reason=f"Tool command: set {switch_id} to {'closed' if close else 'open'}.",
        )
        return self._execute_action(action)

    def set_dispatch(self, device_id: str, p_mw: float) -> ToolResult:
        """Send an active power dispatch command (MW) through the tool layer."""
        action = Action(
            kind="dispatch",
            target_id=device_id,
            value=float(p_mw),
            reason=f"Tool command: set {device_id} dispatch to {p_mw:.3f} MW.",
        )
        return self._execute_action(action)

    def shed_load(self, load_id: str, fraction: float) -> ToolResult:
        """Send a load-shedding command through the tool layer."""
        action = Action(
            kind="shed",
            target_id=load_id,
            value=float(fraction),
            reason=f"Tool command: shed {fraction:.2f} of {load_id}.",
        )
        return self._execute_action(action)
