"""Unit tests for the SimPy Plant, actuation delays, stuck breakers, and snapshots."""

import pytest

from twinguard.grid.backend import NetworkConfig
from twinguard.grid.pandapower_backend import PandapowerBackend
from twinguard.schemas import Action
from twinguard.sim.actuation import ActuationConfig
from twinguard.sim.plant import Plant


def _make_plant(network_kind: str = "ieee33_der") -> Plant:
    backend = PandapowerBackend()
    cfg = NetworkConfig(network_kind=network_kind)
    return Plant(
        backend=backend,
        network_config=cfg,
        actuation_config=ActuationConfig(
            switch_delay_s=2.0, dispatch_delay_s=1.0, shed_delay_s=1.0
        ),
        actuation_seed=42,
    )


def test_plant_advances_clock_on_command() -> None:
    """Applying a switch command advances the SimPy clock by switch_delay_s."""
    plant = _make_plant()
    assert plant.time_s == 0.0
    outcome = plant.apply_command(
        Action(kind="switch", target_id="sw_tie_1", value=True, reason="Test loop close.")
    )
    assert outcome.applied is True
    assert outcome.feasible is True
    assert outcome.safe is False
    assert any(v.kind == "loop_closed" for v in outcome.violations)
    assert plant.time_s == pytest.approx(2.0)


def test_closing_onto_faulted_segment_is_infeasible() -> None:
    """Attempting to close a faulted line switch fails and leaves it open."""
    plant = _make_plant()
    plant.inject_line_fault("sw_line_5")
    outcome = plant.apply_command(
        Action(kind="switch", target_id="sw_line_5", value=True, reason="Bad reclose.")
    )
    assert outcome.applied is False
    assert outcome.feasible is False
    assert outcome.reason == "closing_onto_faulted_segment"


def test_stuck_breaker_and_tripped_inverter_fail() -> None:
    """Stuck breaker and tripped inverter commands fail cleanly without moving state."""
    plant = _make_plant()
    plant.inject_stuck_breaker("sw_line_10", open_first=True)
    sw_out = plant.apply_command(
        Action(kind="switch", target_id="sw_line_10", value=True, reason="Try close stuck.")
    )
    assert sw_out.applied is False
    assert sw_out.feasible is False
    assert sw_out.reason == "stuck_switch"

    plant.inject_pv_trip("pv_1")
    pv_out = plant.apply_command(
        Action(kind="dispatch", target_id="pv_1", value=0.3, reason="Try redispatch tripped PV.")
    )
    assert pv_out.applied is False
    assert pv_out.feasible is False
    assert pv_out.reason == "inverter_tripped"


def test_plant_snapshot_and_restore() -> None:
    """Restoring a plant snapshot reverts SimPy clock, state, and event log."""
    plant = _make_plant()
    snap = plant.snapshot()

    plant.inject_line_fault("sw_line_5")
    plant.advance(5.0)
    assert plant.time_s == pytest.approx(5.0)
    assert len(plant.event_log) == 1

    plant.restore(snap)
    assert plant.time_s == 0.0
    assert plant.event_log == []
    assert plant.true_state().unsupplied_loads == []
