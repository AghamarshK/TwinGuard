"""Rule-based telemetry conflict detector and categorizer."""

from twinguard.schemas import Conflict, SwitchBelief


def detect_conflicts(
    voltages_pu: dict[str, float | None],
    line_loadings_pct: dict[str, float | None],
    switch_history: dict[str, list[bool]],
    battery_soc: float,
    bad_voltage_sensors: list[str],
    diagnostic_targets: list[str] | None = None,
) -> tuple[list[Conflict], dict[str, SwitchBelief], list[str]]:
    """Check physical rules and cross-read consistency, returning conflicts and switch beliefs."""
    conflicts: list[Conflict] = []
    suspected_bad: set[str] = set(bad_voltage_sensors)
    switch_beliefs: dict[str, SwitchBelief] = {}

    for bus_id in bad_voltage_sensors:
        conflicts.append(
            Conflict(
                kind="bad_voltage_sensor",
                element_id=bus_id,
                category="suspected_bad_sensor",
                details=f"WLS/LNR flagged voltage sensor on {bus_id} as inconsistent.",
            )
        )

    # Check impossible battery SoC values.
    if not 0.0 <= battery_soc <= 1.0:
        conflicts.append(
            Conflict(
                kind="impossible_soc",
                element_id="bess_1",
                category="suspected_bad_sensor",
                details=f"Battery SoC {battery_soc:.3f} outside physical range [0, 1].",
            )
        )
        suspected_bad.add("bess_1")

    # Check impossible line loading values (negative or extreme > 500%).
    for line_id, pct in line_loadings_pct.items():
        if pct is not None and (pct < 0.0 or pct > 500.0):
            conflicts.append(
                Conflict(
                    kind="impossible_loading",
                    element_id=line_id,
                    category="suspected_bad_sensor",
                    details=f"Line loading {pct:.1f}% is physically impossible.",
                )
            )
            suspected_bad.add(line_id)

    # Check switch status disagreements across re-reads and open-with-current rule.
    for sw_id, obs_list in switch_history.items():
        if not obs_list:
            continue
        closed_votes = sum(1 for val in obs_list if val)
        total = len(obs_list)
        majority_closed = closed_votes * 2 >= total
        confidence = max(closed_votes, total - closed_votes) / total
        switch_beliefs[sw_id] = SwitchBelief(closed=majority_closed, confidence=confidence)

        if 0 < closed_votes < total:
            if confidence >= 0.66:
                conflicts.append(
                    Conflict(
                        kind="switch_status_flip",
                        element_id=sw_id,
                        category="resolved_by_reread",
                        details=f"{sw_id} fluctuated across {total} reads; majority used.",
                    )
                )
            else:
                conflicts.append(
                    Conflict(
                        kind="switch_status_conflict",
                        element_id=sw_id,
                        category="unresolved",
                        details=(
                            f"{sw_id} evenly split across {total} reads ({closed_votes}/{total})."
                        ),
                    )
                )

        # Rule: switch reported open, yet corresponding line shows non-trivial flow.
        line_key = sw_id.replace("sw_", "") if sw_id.startswith("sw_line_") else None
        if line_key and not majority_closed:
            loading = line_loadings_pct.get(line_key)
            if loading is not None and loading > 5.0:
                conflicts.append(
                    Conflict(
                        kind="open_switch_with_flow",
                        element_id=sw_id,
                        category="unresolved",
                        details=f"{sw_id} reported open while {line_key} carries {loading:.1f}%.",
                    )
                )

    # Cross-check voltage dropout count for severe sensor degradation.
    if voltages_pu:
        dropped = sum(1 for val in voltages_pu.values() if val is None)
        if dropped / len(voltages_pu) > 0.4:
            conflicts.append(
                Conflict(
                    kind="high_voltage_dropout",
                    element_id="telemetry",
                    category="unresolved",
                    details=f"{dropped}/{len(voltages_pu)} bus voltage readings missing.",
                )
            )

    # Cross-check diagnostic tool against switch state (contradictory diagnosis check).
    if diagnostic_targets:
        for target in diagnostic_targets:
            if (
                target in switch_beliefs
                and switch_beliefs[target].closed
                and target.startswith("sw_tie_")
            ):
                conflicts.append(
                    Conflict(
                        kind="diagnosis_switch_mismatch",
                        element_id=target,
                        category="unresolved",
                        details=f"Diagnosis blames tie switch {target} which appears closed.",
                    )
                )

    return conflicts, switch_beliefs, sorted(suspected_bad)
