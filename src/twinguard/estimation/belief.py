"""Belief state builder combining WLS estimation, rule checks, and telemetry reads."""

from typing import Any

from twinguard.estimation.conflicts import detect_conflicts
from twinguard.estimation.wls import detect_voltage_outliers_lnr, estimate_bus_voltages_wls
from twinguard.schemas import BeliefState, ToolResult


def build_belief_state(
    telemetry_reads: list[ToolResult],
    diagnostic_result: ToolResult | None = None,
    voltage_sigma_pu: float = 0.015,
) -> BeliefState:
    """Fuse one or more telemetry ToolResults into a validated BeliefState."""
    valid_reads = [r for r in telemetry_reads if r.ok and r.data]
    if not valid_reads:
        return BeliefState(time_s=0.0, battery_soc=0.5)

    latest_data: dict[str, Any] = valid_reads[-1].data
    time_s = float(latest_data.get("time_s", 0.0))

    # Aggregate bus voltage readings across re-reads for WLS + LNR screening.
    readings_by_bus: dict[str, list[float | None]] = {}
    switch_history: dict[str, list[bool]] = {}
    latest_loadings: dict[str, float | None] = {}

    for read in valid_reads:
        for bus_id, v_pu in read.data.get("bus_voltages_pu", {}).items():
            readings_by_bus.setdefault(bus_id, []).append(v_pu)
        for sw_id, closed in read.data.get("switch_states", {}).items():
            switch_history.setdefault(sw_id, []).append(bool(closed))
        for line_id, pct in read.data.get("line_loading_pct", {}).items():
            if pct is not None:
                latest_loadings[line_id] = float(pct)

    if len(valid_reads) >= 2:
        wls = estimate_bus_voltages_wls(readings_by_bus, measurement_sigma=voltage_sigma_pu)
        est_voltages = wls.estimated_values
        bad_v_sensors = list(wls.bad_sensors)
    else:
        raw_latest_v = latest_data.get("bus_voltages_pu", {})
        est_voltages, bad_v_sensors = detect_voltage_outliers_lnr(
            raw_latest_v, sigma_pu=voltage_sigma_pu
        )

    battery_soc_map = latest_data.get("battery_soc", {})
    raw_soc = float(battery_soc_map.get("bess_1", 0.5))
    clamped_soc = max(0.0, min(1.0, raw_soc))

    diag_targets: list[str] = []
    if diagnostic_result is not None and diagnostic_result.ok:
        diag_targets = list(diagnostic_result.data.get("suspected_elements", []))

    conflicts, switch_beliefs, suspected_bad = detect_conflicts(
        voltages_pu=latest_data.get("bus_voltages_pu", {}),
        line_loadings_pct=latest_loadings,
        switch_history=switch_history,
        battery_soc=raw_soc,
        bad_voltage_sensors=bad_v_sensors,
        diagnostic_targets=diag_targets,
    )

    return BeliefState(
        time_s=time_s,
        switch_status=switch_beliefs,
        estimated_bus_voltages_pu=est_voltages,
        estimated_flows_mw=latest_loadings,
        battery_soc=clamped_soc,
        conflicts=conflicts,
        suspected_bad_sensors=suspected_bad,
    )
