"""Scripted 'perfect operator' restoring each fault type to verify plant solvability."""

from twinguard.scenarios.sampler import Scenario
from twinguard.schemas import Action
from twinguard.sim.events import CommandOutcome
from twinguard.sim.plant import Plant

TIE_FOR_LINE: dict[str, str] = {
    "sw_line_5": "sw_tie_1",
    "sw_line_10": "sw_tie_2",
    "sw_line_28": "sw_tie_3",
}


def build_perfect_actions(scenario: Scenario) -> list[Action]:
    """Return the scripted recovery action sequence for a known scenario fault."""
    fault = scenario.fault
    if fault.fault_type in ("line_fault", "breaker_failure"):
        tie_id = TIE_FOR_LINE.get(fault.target_id, "sw_tie_1")
        return [
            Action(
                kind="switch",
                target_id=tie_id,
                value=True,
                reason=f"Close {tie_id} to restore downstream loads after {fault.target_id}.",
            )
        ]
    if fault.fault_type == "pv_trip":
        return [
            Action(
                kind="dispatch",
                target_id="bess_1",
                value=0.80,
                reason="Increase battery output to compensate for tripped PV.",
            )
        ]
    if fault.fault_type == "battery_derate":
        return [
            Action(
                kind="dispatch",
                target_id="bess_1",
                value=0.30,
                reason="Reduce battery dispatch to stay inside derated rating.",
            )
        ]
    if fault.fault_type == "grid_loss":
        return [
            Action(
                kind="dispatch",
                target_id="bess_1",
                value=0.50,
                reason="Confirm grid-forming battery supports islanded feeder.",
            )
        ]
    raise ValueError(f"Unsupported fault_type: {fault.fault_type!r}")


def run_perfect_operator(plant: Plant, scenario: Scenario) -> list[CommandOutcome]:
    """Execute the scripted recovery sequence directly on the plant (Phase 2 gate only)."""
    outcomes: list[CommandOutcome] = []
    for action in build_perfect_actions(scenario):
        outcomes.append(plant.apply_command(action))
    return outcomes
