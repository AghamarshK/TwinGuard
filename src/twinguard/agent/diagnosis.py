"""Fault diagnosis module producing ranked hypotheses and affected loads from belief."""

from twinguard.schemas import BeliefState, Diagnosis, FaultHypothesis, ToolResult


def diagnose_fault(
    belief: BeliefState,
    diagnostic_result: ToolResult | None = None,
    unsupplied_loads: list[str] | None = None,
) -> Diagnosis:
    """Rank fault hypotheses using the belief state and optional diagnostic tool output."""
    scores: dict[str, float] = {}

    # Evidence 1: diagnostic tool output (weighted by reported tool confidence).
    if diagnostic_result is not None and diagnostic_result.ok:
        tool_conf = float(diagnostic_result.data.get("confidence", 0.7))
        for elem in diagnostic_result.data.get("suspected_elements", []):
            scores[elem] = max(scores.get(elem, 0.0), min(1.0, tool_conf))

    # Evidence 2: open sectionalizing or main switches seen in belief state.
    for sw_id, sw_belief in belief.switch_status.items():
        if not sw_belief.closed and not sw_id.startswith("sw_tie_"):
            bonus = 0.55 * sw_belief.confidence
            scores[sw_id] = max(scores.get(sw_id, 0.0), bonus)

    # Penalize confidence slightly for each unresolved telemetry conflict.
    unresolved_count = sum(1 for c in belief.conflicts if c.category == "unresolved")
    penalty = min(0.45, 0.12 * unresolved_count)

    hypotheses: list[FaultHypothesis] = []
    for elem, raw_score in scores.items():
        adjusted = max(0.05, min(1.0, raw_score - penalty))
        hypotheses.append(FaultHypothesis(fault_element=elem, confidence=round(adjusted, 4)))

    hypotheses.sort(key=lambda h: (-h.confidence, h.fault_element))
    affected = list(unsupplied_loads) if unsupplied_loads is not None else []
    return Diagnosis(hypotheses=hypotheses, affected_loads=affected)
