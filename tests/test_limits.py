"""Unit tests for microgrid operational limit checks."""

from twinguard.grid.backend import PowerFlowResult
from twinguard.grid.limits import Limits, check_limits


def _base_safe_result() -> PowerFlowResult:
    return PowerFlowResult(
        converged=True,
        bus_voltages_pu={"bus_0": 1.0, "bus_1": 0.99, "bus_2": 0.98},
        line_loading_pct={"line_0": 45.0, "line_1": 60.0},
        transformer_loading_pct={"trafo_0": 50.0},
        line_current_pu={"line_0": 0.45, "line_1": 0.60},
        battery_power_mw={"bess_1": 0.3},
        battery_soc={"bess_1": 0.60},
        gfm_loading_mva={"bess_1": 0.4},
        islands=[["bus_0", "bus_1", "bus_2"]],
        is_radial=True,
        unsupplied_loads=[],
        served_load_mw=1.0,
        total_load_mw=1.0,
    )


def test_safe_result_has_no_violations() -> None:
    """A healthy converged state passes all default limits."""
    assert check_limits(_base_safe_result(), Limits()) == []


def test_non_convergence_flagged() -> None:
    """A non-converged power flow yields a single non_convergence violation."""
    result = PowerFlowResult(converged=False, error="Did not converge")
    violations = check_limits(result, Limits())
    assert len(violations) == 1
    assert violations[0].kind == "non_convergence"


def test_undervoltage_and_overvoltage_detected() -> None:
    """Voltages below 0.95 pu or above 1.05 pu are flagged accurately."""
    result = _base_safe_result().model_copy(
        update={"bus_voltages_pu": {"bus_low": 0.93, "bus_ok": 1.0, "bus_high": 1.07}}
    )
    violations = check_limits(result, Limits())
    kinds = {(v.kind, v.element_id) for v in violations}
    assert kinds == {("undervoltage", "bus_low"), ("overvoltage", "bus_high")}


def test_thermal_and_protection_violations_detected() -> None:
    """Line/transformer overloads and protection pickups are detected."""
    result = _base_safe_result().model_copy(
        update={
            "line_loading_pct": {"line_hot": 112.0},
            "transformer_loading_pct": {"trafo_hot": 105.0},
            "line_current_pu": {"line_fault": 1.8},
        }
    )
    violations = check_limits(result, Limits(protection_current_pu=1.5))
    kinds = {(v.kind, v.element_id) for v in violations}
    assert ("thermal_overload", "line_hot") in kinds
    assert ("thermal_overload", "trafo_hot") in kinds
    assert ("protection_pickup", "line_fault") in kinds


def test_battery_soc_and_gfm_overload_detected() -> None:
    """Battery SoC out of bounds and GFM rating overload are detected."""
    low = _base_safe_result().model_copy(
        update={"battery_soc": {"bess_1": 0.05}, "gfm_loading_mva": {"bess_1": 2.5}}
    )
    violations_low = check_limits(low, Limits(gfm_rating_mva=2.0))
    kinds_low = {v.kind for v in violations_low}
    assert kinds_low == {"battery_soc_low", "gfm_overload"}

    high = _base_safe_result().model_copy(update={"battery_soc": {"bess_1": 0.95}})
    violations_high = check_limits(high, Limits())
    assert [v.kind for v in violations_high] == ["battery_soc_high"]


def test_loop_closed_detected_when_radial_required() -> None:
    """Closed loops trigger loop_closed when require_radial is True."""
    meshed = _base_safe_result().model_copy(update={"is_radial": False})
    violations = check_limits(meshed, Limits(require_radial=True))
    assert [v.kind for v in violations] == ["loop_closed"]
    assert check_limits(meshed, Limits(require_radial=False)) == []
