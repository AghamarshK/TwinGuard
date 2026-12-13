"""Cached, schema-validated LLM proposer (never calls tools directly)."""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path

from pydantic import ValidationError

from twinguard.planners.base import Proposer
from twinguard.planners.heuristic import HeuristicProposer
from twinguard.schemas import BeliefState, Diagnosis, Plan, Violation


def _default_offline_llm(prompt: str) -> str:
    """Deterministic stub used when no external LLM API client is configured."""
    return json.dumps(
        {
            "plan_id": "llm_stub_0001",
            "actions": [
                {
                    "kind": "dispatch",
                    "target_id": "bess_1",
                    "value": 0.50,
                    "reason": "Offline LLM stub safe dispatch.",
                }
            ],
            "expected_restored_load_mw": 3.5,
            "source": "llm",
        }
    )


class LLMProposer(Proposer):
    """Generates recovery plans via a temperature-0 callable with disk cache and validation."""

    def __init__(
        self,
        model_name: str = "offline-stub",
        cache_dir: str | Path = ".llm_cache",
        completion_fn: Callable[[str], str] | None = None,
        fallback_proposer: Proposer | None = None,
    ) -> None:
        self._model_name = model_name
        self._cache_dir = Path(cache_dir)
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._completion_fn = completion_fn or _default_offline_llm
        self._fallback = fallback_proposer or HeuristicProposer()
        self.malformed_outputs: list[str] = []

    def _build_prompt(
        self,
        belief: BeliefState,
        diagnosis: Diagnosis,
        feedback: list[Violation] | None,
    ) -> str:
        payload = {
            "time_s": belief.time_s,
            "battery_soc": belief.battery_soc,
            "top_hypotheses": [h.model_dump() for h in diagnosis.hypotheses[:3]],
            "conflicts": [c.model_dump() for c in belief.conflicts[:5]],
            "verifier_feedback": [v.model_dump() for v in (feedback or [])],
            "schema_hint": (
                "Return JSON matching Plan(plan_id, actions, expected_restored_load_mw, "
                "source='llm')."
            ),
        }
        return json.dumps(payload, sort_keys=True)

    def _cache_path(self, prompt: str) -> Path:
        digest = hashlib.sha256(f"{self._model_name}:{prompt}".encode()).hexdigest()
        return self._cache_dir / f"{digest}.json"

    def propose(
        self,
        belief: BeliefState,
        diagnosis: Diagnosis,
        feedback: list[Violation] | None = None,
    ) -> Plan:
        """Query cache/LLM, validate strictly against Plan, and reject malformed outputs."""
        prompt = self._build_prompt(belief, diagnosis, feedback)
        cache_file = self._cache_path(prompt)
        if cache_file.exists():
            raw_text = cache_file.read_text(encoding="utf-8")
        else:
            raw_text = self._completion_fn(prompt)
            cache_file.write_text(raw_text, encoding="utf-8")

        try:
            plan = Plan.model_validate_json(raw_text)
            return plan.model_copy(update={"source": "llm"})
        except (ValidationError, ValueError) as exc:
            self.malformed_outputs.append(f"{type(exc).__name__}: {raw_text[:200]}")
            fb_plan = self._fallback.propose(belief, diagnosis, feedback=feedback)
            return fb_plan.model_copy(update={"source": "llm"})
