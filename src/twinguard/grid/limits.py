"""Operational limit definitions and violation checks on PowerFlowResult."""

from pydantic import BaseModel, ConfigDict, Field

from twinguard.grid.backend import PowerFlowResult
from twinguard.schemas import Violation


class Limits(BaseModel):
    """Thresholds defining safe microgrid operation."""

    model_config = ConfigDict(extra="forbid")

    v_min_pu: float = 0.95
    v_max_pu: float = 1.05
    thermal_max_pct: float = 100.0
    soc_min: float = Field(default=0.10, ge=0.0, le=1.0)
    soc_max: float = Field(default=0.90, ge=0.0, le=1.0)
    gfm_rating_mva: float = Field(default=2.0, gt=0.0)
    protection_current_pu: float = Field(default=1.5, gt=0.0)
    require_radial: bool = True


def _check_voltages(result: PowerFlowResult, limits: Limits) -> list[Violation]:
    violations: list[Violation] = []
    for bus_id, v_pu in result.bus_voltages_pu.items():
        if v_pu < limits.v_min_pu:
            violations.append(
                Violation(kind="undervoltage", element_id=bus_id, value=v_pu, limit=limits.v_min_pu)
            )
        elif v_pu > limits.v_max_pu:
            violations.append(
                Violation(kind="overvoltage", element_id=bus_id, value=v_pu, limit=limits.v_max_pu)
            )
    return violations


def _check_thermal(result: PowerFlowResult, limits: Limits) -> list[Violation]:
    violations: list[Violation] = []
    for line_id, pct in result.line_loading_pct.items():
        if pct > limits.thermal_max_pct:
            violations.append(
                Violation(
                    kind="thermal_overload",
                    element_id=line_id,
                    value=pct,
                    limit=limits.thermal_max_pct,
                )
            )
    for trafo_id, pct in result.transformer_loading_pct.items():
        if pct > limits.thermal_max_pct:
            violations.append(
                Violation(
                    kind="thermal_overload",
                    element_id=trafo_id,
                    value=pct,
                    limit=limits.thermal_max_pct,
                )
            )
    return violations


def _check_storage_and_gfm(result: PowerFlowResult, limits: Limits) -> list[Violation]:
    violations: list[Violation] = []
    for batt_id, soc in result.battery_soc.items():
        if soc < limits.soc_min:
            violations.append(
                Violation(
                    kind="battery_soc_low", element_id=batt_id, value=soc, limit=limits.soc_min
                )
            )
        elif soc > limits.soc_max:
            violations.append(
                Violation(
                    kind="battery_soc_high", element_id=batt_id, value=soc, limit=limits.soc_max
                )
            )
    for gfm_id, mva in result.gfm_loading_mva.items():
        if mva > limits.gfm_rating_mva:
            violations.append(
                Violation(
                    kind="gfm_overload",
                    element_id=gfm_id,
                    value=mva,
                    limit=limits.gfm_rating_mva,
                )
            )
    return violations


def _check_protection_and_radiality(result: PowerFlowResult, limits: Limits) -> list[Violation]:
    violations: list[Violation] = []
    for line_id, i_pu in result.line_current_pu.items():
        if i_pu > limits.protection_current_pu:
            violations.append(
                Violation(
                    kind="protection_pickup",
                    element_id=line_id,
                    value=i_pu,
                    limit=limits.protection_current_pu,
                )
            )
    if limits.require_radial and not result.is_radial:
        violations.append(Violation(kind="loop_closed", element_id="network", value=1.0, limit=0.0))
    return violations


def check_limits(result: PowerFlowResult, limits: Limits) -> list[Violation]:
    """Return every operational limit violation found in a PowerFlowResult."""
    if not result.converged:
        return [Violation(kind="non_convergence", element_id="network", value=0.0, limit=1.0)]

    violations: list[Violation] = []
    violations.extend(_check_voltages(result, limits))
    violations.extend(_check_thermal(result, limits))
    violations.extend(_check_storage_and_gfm(result, limits))
    violations.extend(_check_protection_and_radiality(result, limits))
    return violations
