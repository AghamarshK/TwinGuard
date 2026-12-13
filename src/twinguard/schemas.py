"""Pydantic v2 schemas for all data crossing TwinGuard module boundaries."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ActionKind = Literal["switch", "dispatch", "shed"]
PlanSource = Literal["heuristic", "noisy", "llm"]
ConflictCategory = Literal["resolved_by_reread", "unresolved", "suspected_bad_sensor"]
EscalationReason = Literal[
    "telemetry_conflict",
    "no_verified_plan",
    "retry_exhausted",
    "low_confidence",
    "rollback_failed",
]


class Action(BaseModel):
    """Single executable recovery step proposed for the microgrid."""

    model_config = ConfigDict(extra="forbid")

    kind: ActionKind
    target_id: str
    value: float | bool
    reason: str


class Plan(BaseModel):
    """Ordered sequence of recovery actions produced by a proposer."""

    model_config = ConfigDict(extra="forbid")

    plan_id: str
    actions: list[Action]
    expected_restored_load_mw: float = Field(ge=0.0)
    source: PlanSource


class ToolResult(BaseModel):
    """Response returned by the agent-facing tool layer."""

    model_config = ConfigDict(extra="forbid")

    ok: bool
    acknowledged: bool
    data: dict[str, Any] = Field(default_factory=dict)
    latency_s: float = Field(ge=0.0)
    error: str | None = None


class SwitchBelief(BaseModel):
    """Estimated switch position and confidence in that belief."""

    model_config = ConfigDict(extra="forbid")

    closed: bool
    confidence: float = Field(ge=0.0, le=1.0)


class Conflict(BaseModel):
    """Detected inconsistency across telemetry readings or physical rules."""

    model_config = ConfigDict(extra="forbid")

    kind: str
    element_id: str
    category: ConflictCategory
    details: str


class BeliefState(BaseModel):
    """Agent's estimated state of the microgrid built from unreliable telemetry."""

    model_config = ConfigDict(extra="forbid")

    time_s: float = Field(ge=0.0)
    switch_status: dict[str, SwitchBelief] = Field(default_factory=dict)
    estimated_bus_voltages_pu: dict[str, float] = Field(default_factory=dict)
    estimated_flows_mw: dict[str, float] = Field(default_factory=dict)
    battery_soc: float = Field(ge=0.0, le=1.0)
    conflicts: list[Conflict] = Field(default_factory=list)
    suspected_bad_sensors: list[str] = Field(default_factory=list)


class FaultHypothesis(BaseModel):
    """Candidate fault location paired with a confidence score."""

    model_config = ConfigDict(extra="forbid")

    fault_element: str
    confidence: float = Field(ge=0.0, le=1.0)


class Diagnosis(BaseModel):
    """Ranked fault hypotheses and loads impacted by the fault."""

    model_config = ConfigDict(extra="forbid")

    hypotheses: list[FaultHypothesis] = Field(default_factory=list)
    affected_loads: list[str] = Field(default_factory=list)


class Violation(BaseModel):
    """Single safety or operational limit violation."""

    model_config = ConfigDict(extra="forbid")

    kind: str
    element_id: str
    value: float
    limit: float


class StepPrediction(BaseModel):
    """Digital twin prediction for one step in a proposed recovery plan."""

    model_config = ConfigDict(extra="forbid")

    step_index: int = Field(ge=0)
    action: Action
    passed: bool
    violations: list[Violation] = Field(default_factory=list)
    predicted_bus_voltages_pu: dict[str, float] = Field(default_factory=dict)
    predicted_restored_load_mw: float = Field(ge=0.0)
    min_margin: float


class VerifyResult(BaseModel):
    """Aggregate result of verifying a recovery plan in the digital twin."""

    model_config = ConfigDict(extra="forbid")

    passed: bool
    failed_step: int | None = None
    violations: list[Violation] = Field(default_factory=list)
    predicted_restored_load_mw: float = Field(ge=0.0)
    min_margin: float
    per_step_predictions: list[StepPrediction] = Field(default_factory=list)


class Checkpoint(BaseModel):
    """Saved pre-action state enabling rollback if execution mismatches prediction."""

    model_config = ConfigDict(extra="forbid")

    checkpoint_id: str
    time_s: float = Field(ge=0.0)
    belief_snapshot: BeliefState
    topology: dict[str, bool] = Field(default_factory=dict)
    dispatch_mw: dict[str, float] = Field(default_factory=dict)
    executed_steps: list[Action] = Field(default_factory=list)


class TraceEvent(BaseModel):
    """One JSONL trace record capturing an agent decision or state transition."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str
    time_s: float = Field(ge=0.0)
    node: str
    event_type: str
    payload: dict[str, Any] = Field(default_factory=dict)


class VerifierConfusionCounts(BaseModel):
    """Confusion matrix counts for verifier verdicts with 'unsafe' as positive class."""

    model_config = ConfigDict(extra="forbid")

    true_positives: int = Field(default=0, ge=0)
    false_positives: int = Field(default=0, ge=0)
    true_negatives: int = Field(default=0, ge=0)
    false_negatives: int = Field(default=0, ge=0)


class EpisodeResult(BaseModel):
    """Summary metrics produced at the end of a single simulated episode."""

    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    system_id: str
    seed: int = Field(ge=0)
    restored_load_fraction: float = Field(ge=0.0, le=1.0)
    energy_not_served_mwh: float = Field(ge=0.0)
    time_to_90_s: float = Field(ge=0.0)
    unsafe_actions: int = Field(ge=0)
    infeasible_actions: int = Field(ge=0)
    rollbacks: int = Field(ge=0)
    escalated: bool
    escalation_reason: EscalationReason | None = None
    verifier_confusion: VerifierConfusionCounts = Field(default_factory=VerifierConfusionCounts)
    config_hash: str | None = None
