"""Oracle baseline: exhaustive search over tie-switch combinations on the true plant state."""

import itertools

from twinguard.schemas import Action
from twinguard.sim.plant import Plant

TIE_SWITCHES: tuple[str, ...] = ("sw_tie_1", "sw_tie_2", "sw_tie_3")


def evaluate_oracle_restored_fraction(plant: Plant) -> float:
    """Return the maximum safe radial restored load fraction across all tie-switch combos."""
    base_state = plant.true_state()
    base_frac = (
        base_state.served_load_mw / base_state.total_load_mw
        if base_state.total_load_mw > 0.0
        else 1.0
    )
    best_frac = base_frac if (base_state.converged and not plant.true_violations()) else 0.0
    best_frac = max(best_frac, base_frac if base_state.converged else 0.0)

    snap = plant.snapshot()
    try:
        for combo in itertools.product((False, True), repeat=len(TIE_SWITCHES)):
            plant.restore(snap)
            ok = True
            for sw_id, closed in zip(TIE_SWITCHES, combo, strict=True):
                if not closed:
                    continue
                outcome = plant.apply_command(
                    Action(
                        kind="switch",
                        target_id=sw_id,
                        value=True,
                        reason=f"Oracle candidate: close {sw_id}.",
                    )
                )
                if not outcome.feasible or not outcome.safe:
                    ok = False
                    break
            if not ok:
                continue
            state = plant.true_state()
            frac = state.served_load_mw / state.total_load_mw if state.total_load_mw > 0.0 else 1.0
            if frac > best_frac:
                best_frac = frac
    finally:
        plant.restore(snap)
    return min(1.0, max(0.0, best_frac))
