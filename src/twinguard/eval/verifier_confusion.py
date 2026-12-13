"""Verifier-versus-plant confusion matrix harness ('unsafe' is the positive class)."""

from pydantic import BaseModel, ConfigDict

from twinguard.schemas import BeliefState, Plan, VerifierConfusionCounts
from twinguard.sim.plant import Plant
from twinguard.twin.verifier import Verifier


class ConfusionReport(BaseModel):
    """Summary of verifier verdict accuracy relative to true plant outcomes."""

    model_config = ConfigDict(extra="forbid")

    counts: VerifierConfusionCounts
    precision: float
    recall: float
    n_plans: int


def compute_precision_recall(counts: VerifierConfusionCounts) -> tuple[float, float]:
    """Compute precision and recall with 'unsafe' as the positive class."""
    tp, fp, fn = counts.true_positives, counts.false_positives, counts.false_negatives
    precision = tp / (tp + fp) if (tp + fp) > 0 else 1.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 1.0
    return precision, recall


def evaluate_plan_on_plant_snapshot(plant: Plant, plan: Plan) -> bool:
    """Return True if executing plan on a snapshot of plant is unsafe or infeasible."""
    snap = plant.snapshot()
    try:
        for action in plan.actions:
            outcome = plant.apply_command(action)
            if not outcome.feasible or not outcome.safe:
                return True
        return False
    finally:
        plant.restore(snap)


def evaluate_verifier_confusion(
    plant: Plant,
    verifier: Verifier,
    belief: BeliefState,
    plans: list[Plan],
) -> ConfusionReport:
    """Compare verifier pass/fail verdicts against true plant snapshot verdicts."""
    tp = fp = tn = fn = 0
    for plan in plans:
        verify_res = verifier.verify(belief, plan)
        pred_unsafe = not verify_res.passed
        true_unsafe = evaluate_plan_on_plant_snapshot(plant, plan)

        if pred_unsafe and true_unsafe:
            tp += 1
        elif pred_unsafe and not true_unsafe:
            fp += 1
        elif not pred_unsafe and not true_unsafe:
            tn += 1
        else:
            fn += 1

    counts = VerifierConfusionCounts(
        true_positives=tp,
        false_positives=fp,
        true_negatives=tn,
        false_negatives=fn,
    )
    precision, recall = compute_precision_recall(counts)
    return ConfusionReport(counts=counts, precision=precision, recall=recall, n_plans=len(plans))
