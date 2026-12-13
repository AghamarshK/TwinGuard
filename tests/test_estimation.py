"""Unit tests for WLS estimation, bad-data flagging, conflicts, belief, and diagnosis."""

import pytest

from twinguard.agent.diagnosis import diagnose_fault
from twinguard.estimation.belief import build_belief_state
from twinguard.estimation.conflicts import detect_conflicts
from twinguard.estimation.wls import detect_voltage_outliers_lnr, estimate_bus_voltages_wls
from twinguard.schemas import ToolResult


def test_wls_recovers_state_and_flags_bad_reading() -> None:
    """WLS averages small noise and flags a large outlier via LNR screening."""
    readings = {
        "bus_1": [1.001, 0.999, 1.000, 1.002, 0.998],
        "bus_2": [0.990, 0.991, 0.989, 1.250, 0.990],
    }
    est = estimate_bus_voltages_wls(readings, measurement_sigma=0.01, lnr_threshold=3.0)
    assert est.estimated_values["bus_1"] == pytest.approx(1.000, abs=0.003)
    assert est.estimated_values["bus_2"] == pytest.approx(0.990, abs=0.005)
    assert "bus_2" in est.bad_sensors
    assert "bus_1" not in est.bad_sensors


def test_spatial_lnr_flags_impossible_voltage() -> None:
    """Spatial LNR flags extreme single-bus voltage errors relative to feeder median."""
    voltages = {"bus_0": 1.00, "bus_1": 0.99, "bus_2": 0.98, "bus_3": 1.65}
    est, bad = detect_voltage_outliers_lnr(voltages)
    assert bad == ["bus_3"]
    assert est["bus_3"] == pytest.approx(0.995, abs=0.01)


def test_conflict_detector_flags_open_switch_with_flow_and_impossible_soc() -> None:
    """Rule checks catch open switch carrying current and out-of-range battery SoC."""
    conflicts, beliefs, suspected = detect_conflicts(
        voltages_pu={"bus_1": 1.0},
        line_loadings_pct={"line_5": 42.0},
        switch_history={"sw_line_5": [False, False, False]},
        battery_soc=1.25,
        bad_voltage_sensors=[],
    )
    kinds = {c.kind for c in conflicts}
    assert "open_switch_with_flow" in kinds
    assert "impossible_soc" in kinds
    assert "bess_1" in suspected
    assert beliefs["sw_line_5"].closed is False
    assert beliefs["sw_line_5"].confidence == pytest.approx(1.0)


def test_belief_builder_and_diagnosis_rank_true_fault() -> None:
    """Belief builder fuses re-reads and diagnosis ranks the fault element first."""
    read_1 = ToolResult(
        ok=True,
        acknowledged=True,
        latency_s=0.2,
        data={
            "time_s": 10.0,
            "bus_voltages_pu": {"bus_1": 1.00, "bus_2": 0.99},
            "line_loading_pct": {"line_1": 40.0},
            "switch_states": {"sw_line_5": False, "sw_tie_1": False},
            "battery_soc": {"bess_1": 0.65},
            "unsupplied_loads": ["load_6", "load_7"],
        },
    )
    read_2 = read_1.model_copy(deep=True)
    diag_tool = ToolResult(
        ok=True,
        acknowledged=True,
        latency_s=0.2,
        data={"suspected_elements": ["sw_line_5"], "confidence": 0.85},
    )
    belief = build_belief_state([read_1, read_2], diagnostic_result=diag_tool)
    diagnosis = diagnose_fault(belief, diagnostic_result=diag_tool, unsupplied_loads=["load_6"])
    assert belief.battery_soc == pytest.approx(0.65)
    assert diagnosis.hypotheses[0].fault_element == "sw_line_5"
    assert diagnosis.hypotheses[0].confidence == pytest.approx(0.85)
    assert diagnosis.affected_loads == ["load_6"]
