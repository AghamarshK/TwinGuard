"""Tests for fault-injection configs, statistical fault rates, and silent failures."""

from pathlib import Path

import pytest

from twinguard.grid.backend import NetworkConfig
from twinguard.grid.pandapower_backend import PandapowerBackend
from twinguard.sim.plant import Plant
from twinguard.telemetry.injectors import (
    FaultInjectionConfig,
    SensorFaultConfig,
    ToolFaultConfig,
    load_fault_config,
)
from twinguard.telemetry.sensors import SensorModel
from twinguard.telemetry.tools import SimulatedToolLayer

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("level", ["none", "low", "medium", "high"])
def test_fault_yaml_configs_load(level: str) -> None:
    """All four standard fault-injection YAML files load and match their level."""
    cfg = load_fault_config(REPO_ROOT / "configs" / "faults" / f"{level}.yaml")
    assert cfg.level == level


def test_sensor_dropout_rate_matches_config_over_10000_samples() -> None:
    """Realized dropout rate over 10,000 samples matches configured probability."""
    target_prob = 0.06
    model = SensorModel(SensorFaultConfig(dropout_prob=target_prob), seed=123)
    n_samples = 10_000
    dropped = 0
    for _ in range(n_samples):
        if model.corrupt_scalar("v:bus_1", 1.0, noise_sigma=0.0) is None:
            dropped += 1
    rate = dropped / n_samples
    assert rate == pytest.approx(target_prob, abs=0.015)


def test_sensor_stuck_at_freezes_value() -> None:
    """Stuck-at fault freezes a reading at its last observed value."""
    model = SensorModel(SensorFaultConfig(stuck_at_prob=1.0, stuck_at_duration_steps=3), seed=7)
    first = model.corrupt_scalar("v:bus_1", 1.00, noise_sigma=0.0)
    second = model.corrupt_scalar("v:bus_1", 0.50, noise_sigma=0.0)
    assert first == pytest.approx(1.00)
    assert second == pytest.approx(1.00)


def test_tool_timeout_rate_matches_config_over_10000_samples() -> None:
    """Realized tool timeout rate over 10,000 calls matches configured probability."""
    plant = Plant(
        backend=PandapowerBackend(),
        network_config=NetworkConfig(network_kind="minimal_island"),
    )
    target_prob = 0.12
    tools = SimulatedToolLayer(
        plant=plant,
        fault_config=FaultInjectionConfig(
            level="high",
            tools=ToolFaultConfig(timeout_prob=target_prob),
        ),
        sensor_seed=1,
        tool_seed=2,
    )
    n_samples = 10_000
    timeouts = 0
    for _ in range(n_samples):
        res = tools.run_diagnosis()
        if not res.ok and res.error == "timeout":
            timeouts += 1
    rate = timeouts / n_samples
    assert rate == pytest.approx(target_prob, abs=0.02)


def test_silent_failure_acknowledged_without_changing_plant() -> None:
    """Silent failure returns ok=True, acknowledged=True while leaving the plant unchanged."""
    plant = Plant(
        backend=PandapowerBackend(),
        network_config=NetworkConfig(network_kind="minimal_island"),
    )
    tools = SimulatedToolLayer(
        plant=plant,
        fault_config=FaultInjectionConfig(
            level="high",
            tools=ToolFaultConfig(silent_failure_prob=1.0),
        ),
        sensor_seed=1,
        tool_seed=2,
    )
    before_switches = plant.true_switch_states()
    result = tools.operate_switch("sw_main", close=False)
    after_switches = plant.true_switch_states()

    assert result.ok is True
    assert result.acknowledged is True
    assert result.error is None
    assert before_switches == after_switches
    assert plant.event_log == []
