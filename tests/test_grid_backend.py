"""Unit tests for PandapowerBackend core operations and islanding."""

import pytest

from twinguard.grid.backend import NetworkConfig
from twinguard.grid.limits import Limits, check_limits
from twinguard.grid.pandapower_backend import PandapowerBackend


def test_minimal_island_converges_and_balances_power() -> None:
    """Opening sw_main isolates PV + load + GFM battery, which balances as slack."""
    backend = PandapowerBackend()
    backend.load_network(NetworkConfig(network_kind="minimal_island"))

    connected = backend.run_power_flow()
    assert connected.converged is True
    assert connected.is_radial is True
    assert connected.unsupplied_loads == []
    assert check_limits(connected, Limits()) == []

    backend.set_switch("sw_main", False)
    islanded = backend.run_power_flow()
    assert islanded.converged is True
    assert islanded.is_radial is True
    assert len(islanded.islands) == 2
    assert islanded.unsupplied_loads == []
    # Load (0.35 MW) - PV (0.25 MW) = ~0.10 MW supplied by GFM battery slack.
    assert islanded.battery_power_mw["bess_1"] == pytest.approx(0.10, abs=0.01)
    assert check_limits(islanded, Limits()) == []


def test_snapshot_and_restore_identical_state() -> None:
    """Restoring a snapshot reproduces identical power flow results and switches."""
    backend = PandapowerBackend()
    backend.load_network(NetworkConfig(network_kind="ieee33_der"))
    baseline_snap = backend.snapshot()
    baseline_result = backend.run_power_flow()

    backend.set_switch("sw_tie_1", True)
    backend.set_dispatch("bess_1", 0.9)
    backend.shed_load("load_2", 0.5)
    changed_result = backend.run_power_flow()
    assert changed_result.is_radial is False
    assert changed_result.served_load_mw < baseline_result.served_load_mw

    backend.restore(baseline_snap)
    restored_result = backend.run_power_flow()
    assert restored_result.is_radial is True
    assert restored_result.served_load_mw == pytest.approx(baseline_result.served_load_mw)
    assert restored_result.bus_voltages_pu == pytest.approx(baseline_result.bus_voltages_pu)
    assert restored_result.unsupplied_loads == baseline_result.unsupplied_loads


def test_unsupplied_loads_after_opening_feeder_and_shedding() -> None:
    """De-energized downstream loads and fully shed loads appear in unsupplied_loads()."""
    backend = PandapowerBackend()
    backend.load_network(NetworkConfig(network_kind="ieee33_der"))
    assert backend.unsupplied_loads() == []

    backend.set_switch("sw_line_29", False)
    unsup = set(backend.unsupplied_loads())
    assert "load_30" in unsup
    assert "load_31" in unsup
    assert "load_32" in unsup

    backend.shed_load("load_2", 1.0)
    assert "load_2" in backend.unsupplied_loads()


def test_loop_detection_on_tie_switch_closure() -> None:
    """Closing a tie switch without opening a sectionalizer creates a loop."""
    backend = PandapowerBackend()
    backend.load_network(NetworkConfig(network_kind="ieee33_der"))
    assert backend.is_radial() is True

    backend.set_switch("sw_tie_1", True)
    assert backend.is_radial() is False
    result = backend.run_power_flow()
    assert result.converged is True
    violations = check_limits(result, Limits(require_radial=True))
    assert any(v.kind == "loop_closed" for v in violations)


def test_invalid_identifiers_and_shed_fraction_raise() -> None:
    """Invalid switches, devices, loads, and out-of-range shed fractions fail loudly."""
    backend = PandapowerBackend()
    backend.load_network(NetworkConfig(network_kind="minimal_island"))

    with pytest.raises(KeyError):
        backend.set_switch("sw_does_not_exist", False)
    with pytest.raises(KeyError):
        backend.set_dispatch("pv_missing", 0.1)
    with pytest.raises(KeyError):
        backend.shed_load("load_missing", 0.5)
    with pytest.raises(ValueError):
        backend.shed_load("load_3", 1.2)
