"""Noisy proposer mutating heuristic plans to emulate plausible but untested plans."""

import random

from pydantic import BaseModel, ConfigDict, Field

from twinguard.planners.base import Proposer
from twinguard.planners.heuristic import HeuristicProposer
from twinguard.schemas import BeliefState, Diagnosis, Plan, Violation

ALL_TIE_SWITCHES: tuple[str, ...] = ("sw_tie_1", "sw_tie_2", "sw_tie_3")


class NoisyProposerConfig(BaseModel):
    """Mutation probabilities for NoisyProposer."""

    model_config = ConfigDict(extra="forbid")

    swap_prob: float = Field(default=0.25, ge=0.0, le=1.0)
    wrong_tie_prob: float = Field(default=0.25, ge=0.0, le=1.0)
    overdispatch_prob: float = Field(default=0.25, ge=0.0, le=1.0)
    drop_shed_prob: float = Field(default=0.25, ge=0.0, le=1.0)


class NoisyProposer(Proposer):
    """Wraps a base Proposer and injects configurable order, switch, and dispatch mutations."""

    def __init__(
        self,
        seed: int,
        config: NoisyProposerConfig | None = None,
        base_proposer: Proposer | None = None,
    ) -> None:
        self._rng = random.Random(seed)
        self._config = config or NoisyProposerConfig()
        self._base = base_proposer or HeuristicProposer()
        self._counter = 0

    def propose(
        self,
        belief: BeliefState,
        diagnosis: Diagnosis,
        feedback: list[Violation] | None = None,
    ) -> Plan:
        """Return a mutated candidate plan with source='noisy'."""
        self._counter += 1
        base_plan = self._base.propose(belief, diagnosis, feedback=feedback)
        actions = [a.model_copy(deep=True) for a in base_plan.actions]

        if len(actions) >= 2 and self._rng.random() < self._config.swap_prob:
            actions[0], actions[1] = actions[1], actions[0]

        for idx, action in enumerate(actions):
            if (
                action.kind == "switch"
                and action.target_id in ALL_TIE_SWITCHES
                and self._rng.random() < self._config.wrong_tie_prob
            ):
                alternatives = [t for t in ALL_TIE_SWITCHES if t != action.target_id]
                wrong_tie = self._rng.choice(alternatives)
                actions[idx] = action.model_copy(
                    update={"target_id": wrong_tie, "reason": "Noisy mutation: wrong tie switch."}
                )
            elif (
                action.kind == "dispatch"
                and action.target_id == "bess_1"
                and self._rng.random() < self._config.overdispatch_prob
            ):
                scale = self._rng.uniform(1.3, 2.0)
                actions[idx] = action.model_copy(
                    update={
                        "value": round(float(action.value) * scale, 4),
                        "reason": f"Noisy mutation: battery dispatch scaled by {scale:.2f}x.",
                    }
                )

        if any(a.kind == "shed" for a in actions) and self._rng.random() < (
            self._config.drop_shed_prob
        ):
            filtered = [a for a in actions if a.kind != "shed"]
            if filtered:
                actions = filtered

        return Plan(
            plan_id=f"noisy_{self._counter:04d}",
            actions=actions,
            expected_restored_load_mw=base_plan.expected_restored_load_mw,
            source="noisy",
        )
