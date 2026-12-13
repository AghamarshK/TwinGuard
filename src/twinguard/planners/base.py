"""Abstract proposer interface shared by heuristic, noisy, and LLM planners."""

from abc import ABC, abstractmethod

from twinguard.schemas import BeliefState, Diagnosis, Plan, Violation


class Proposer(ABC):
    """Generates an ordered recovery Plan from belief state, diagnosis, and verifier feedback."""

    @abstractmethod
    def propose(
        self,
        belief: BeliefState,
        diagnosis: Diagnosis,
        feedback: list[Violation] | None = None,
    ) -> Plan:
        """Return a candidate recovery Plan; feedback carries prior verifier violations."""
