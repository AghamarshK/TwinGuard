"""Deterministic priority-based recovery plan proposer (reference planner)."""

from twinguard.planners.base import Proposer
from twinguard.schemas import Action, BeliefState, Diagnosis, Plan, Violation

TIE_FOR_LINE: dict[str, str] = {
    "sw_line_5": "sw_tie_1",
    "sw_line_10": "sw_tie_2",
    "sw_line_28": "sw_tie_3",
}


class HeuristicProposer(Proposer):
    """Rule-based reference proposer producing valid radial restoration plans."""

    def __init__(self) -> None:
        self._counter = 0

    def _next_plan_id(self) -> str:
        self._counter += 1
        return f"heur_{self._counter:04d}"

    def propose(
        self,
        belief: BeliefState,
        diagnosis: Diagnosis,
        feedback: list[Violation] | None = None,
    ) -> Plan:
        """Propose a recovery plan addressing the top-ranked fault hypothesis."""
        actions: list[Action] = []
        top_fault = diagnosis.hypotheses[0].fault_element if diagnosis.hypotheses else None
        violation_kinds = {v.kind for v in (feedback or [])}

        # Repair reaction if previous verification failed on battery/GFM/voltage overload.
        if (
            "gfm_overload" in violation_kinds
            or "undervoltage" in violation_kinds
            or "thermal_overload" in violation_kinds
        ):
            actions.append(
                Action(
                    kind="shed",
                    target_id="load_31",
                    value=0.5,
                    reason="Shed deferrable load to relieve violation reported by verifier.",
                )
            )
            actions.append(
                Action(
                    kind="dispatch",
                    target_id="bess_1",
                    value=0.35,
                    reason="Conservative battery dispatch after verifier feedback.",
                )
            )
            return Plan(
                plan_id=self._next_plan_id(),
                actions=actions,
                expected_restored_load_mw=3.5,
                source="heuristic",
            )

        if top_fault in TIE_FOR_LINE:
            tie_id = TIE_FOR_LINE[top_fault]
            sw_belief = belief.switch_status.get(top_fault)
            if sw_belief is not None and sw_belief.closed:
                actions.append(
                    Action(
                        kind="switch",
                        target_id=top_fault,
                        value=False,
                        reason=f"Isolate {top_fault} before closing tie {tie_id}.",
                    )
                )
            actions.append(
                Action(
                    kind="switch",
                    target_id=tie_id,
                    value=True,
                    reason=f"Close {tie_id} to restore downstream feeder section.",
                )
            )
        elif top_fault and top_fault.startswith("pv_"):
            actions.append(
                Action(
                    kind="dispatch",
                    target_id="bess_1",
                    value=0.80,
                    reason=f"Compensate for tripped {top_fault} using battery dispatch.",
                )
            )
        elif top_fault == "bess_1":
            actions.append(
                Action(
                    kind="dispatch",
                    target_id="bess_1",
                    value=0.30,
                    reason="Reduce battery dispatch to respect derated rating.",
                )
            )
        elif top_fault == "sw_main":
            actions.append(
                Action(
                    kind="dispatch",
                    target_id="bess_1",
                    value=0.50,
                    reason="Maintain grid-forming battery support in islanded mode.",
                )
            )
        else:
            actions.append(
                Action(
                    kind="dispatch",
                    target_id="bess_1",
                    value=0.50,
                    reason="Default safe battery dispatch when no specific switch fault is found.",
                )
            )

        return Plan(
            plan_id=self._next_plan_id(),
            actions=actions,
            expected_restored_load_mw=3.7,
            source="heuristic",
        )
