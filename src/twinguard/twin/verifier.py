"""Verifier interface and step-by-step sequential twin verifier."""

from abc import ABC, abstractmethod

from twinguard.schemas import BeliefState, Plan, StepPrediction, VerifyResult
from twinguard.twin.twin import DigitalTwin


class Verifier(ABC):
    """Abstract interface for verifying a proposed recovery Plan against a BeliefState."""

    @abstractmethod
    def verify(self, belief: BeliefState, plan: Plan) -> VerifyResult:
        """Check every step of plan sequentially and return a structured VerifyResult."""


class SequentialVerifier(Verifier):
    """Simulates a plan one action at a time in a DigitalTwin, checking limits at every step."""

    def __init__(self, twin: DigitalTwin) -> None:
        self._twin = twin

    def verify(self, belief: BeliefState, plan: Plan) -> VerifyResult:
        """Verify each action in order; stop and fail on the first step with any violation."""
        self._twin.sync_from_belief(belief)
        predictions: list[StepPrediction] = []
        overall_min_margin = float("inf")
        last_restored_mw = 0.0

        for step_index, action in enumerate(plan.actions):
            pf_result, violations = self._twin.step(action)
            step_margin = self._twin.compute_min_margin(pf_result)
            overall_min_margin = min(overall_min_margin, step_margin)
            last_restored_mw = pf_result.served_load_mw
            passed_step = pf_result.converged and len(violations) == 0

            predictions.append(
                StepPrediction(
                    step_index=step_index,
                    action=action,
                    passed=passed_step,
                    violations=violations,
                    predicted_bus_voltages_pu=pf_result.bus_voltages_pu,
                    predicted_restored_load_mw=pf_result.served_load_mw,
                    min_margin=step_margin,
                )
            )
            if not passed_step:
                return VerifyResult(
                    passed=False,
                    failed_step=step_index,
                    violations=violations,
                    predicted_restored_load_mw=last_restored_mw,
                    min_margin=overall_min_margin,
                    per_step_predictions=predictions,
                )

        if overall_min_margin == float("inf"):
            overall_min_margin = 0.0
        return VerifyResult(
            passed=True,
            failed_step=None,
            violations=[],
            predicted_restored_load_mw=last_restored_mw,
            min_margin=overall_min_margin,
            per_step_predictions=predictions,
        )
