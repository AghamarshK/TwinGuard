"""Tests for reproducible scenario sampling, fault signatures, and perfect operator."""

import pytest

from twinguard.grid.pandapower_backend import PandapowerBackend
from twinguard.scenarios.faults import ALL_FAULT_TYPES, FaultType, apply_fault_to_plant
from twinguard.scenarios.perfect_operator import run_perfect_operator
from twinguard.scenarios.sampler import sample_scenario
from twinguard.sim.plant import Plant


def _run_fault_and_recover(seed: int, fault_type: FaultType) -> tuple[Plant, list[str], float]:
    scenario = sample_scenario(seed=seed, fault_type=fault_type)
    plant = Plant(backend=PandapowerBackend(), network_config=scenario.network_config)
    apply_fault_to_plant(plant, scenario.fault)
    post_fault_unsup = list(plant.true_state().unsupplied_loads)
    outcomes = run_perfect_operator(plant, scenario)
    assert all(o.applied and o.feasible for o in outcomes)
    state = plant.true_state()
    restored_fraction = state.served_load_mw / state.total_load_mw
    return plant, post_fault_unsup, restored_fraction


def test_same_seed_gives_identical_scenario_and_timeline() -> None:
    """Same seed produces identical scenarios and plant event timelines."""
    s1 = sample_scenario(seed=7, fault_type="line_fault")
    s2 = sample_scenario(seed=7, fault_type="line_fault")
    assert s1 == s2

    p1, u1, r1 = _run_fault_and_recover(7, "line_fault")
    p2, u2, r2 = _run_fault_and_recover(7, "line_fault")
    assert u1 == u2
    assert r1 == pytest.approx(r2)
    assert p1.event_log == p2.event_log


@pytest.mark.parametrize("fault_type", ALL_FAULT_TYPES)
def test_perfect_operator_restores_every_fault_type(fault_type: FaultType) -> None:
    """The scripted perfect operator restores every fault type to full feasible supply."""
    plant, post_fault_unsup, restored_fraction = _run_fault_and_recover(11, fault_type)
    state = plant.true_state()
    assert state.converged is True
    assert state.is_radial is True
    assert restored_fraction == pytest.approx(1.0, abs=1e-4)
    assert state.unsupplied_loads == []
    if fault_type in ("line_fault", "breaker_failure"):
        assert len(post_fault_unsup) > 0
