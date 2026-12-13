"""Agent configuration, LangGraph state definition, and JSONL trace logger."""

from pathlib import Path
from typing import Any, TypedDict

from pydantic import BaseModel, ConfigDict, Field

from twinguard.schemas import (
    Action,
    BeliefState,
    Checkpoint,
    Diagnosis,
    EscalationReason,
    Plan,
    ToolResult,
    TraceEvent,
    VerifyResult,
    Violation,
)


class AgentConfig(BaseModel):
    """Configurable budgets and ablation switches controlling the recovery agent."""

    model_config = ConfigDict(extra="forbid")

    use_verifier: bool = True
    use_checkpoints: bool = True
    allow_escalation: bool = True
    max_rereads: int = Field(default=3, ge=0)
    min_diagnosis_confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    max_proposals: int = Field(default=3, ge=1)
    max_retries_per_step: int = Field(default=2, ge=0)
    confirm_voltage_tol_pu: float = Field(default=0.05, gt=0.0)
    operator_delay_s: float = Field(default=60.0, ge=0.0)
    voltage_sigma_pu: float = Field(default=0.015, gt=0.0)


class AgentState(TypedDict, total=False):
    """Mutable state passed between nodes in the TwinGuard LangGraph workflow."""

    episode_id: str
    time_s: float
    telemetry_reads: list[ToolResult]
    diagnostic_result: ToolResult | None
    rereads: int
    belief: BeliefState | None
    diagnosis: Diagnosis | None
    proposal_count: int
    current_plan: Plan | None
    step_index: int
    verify_result: VerifyResult | None
    verifier_feedback: list[Violation] | None
    checkpoints: list[Checkpoint]
    executed_actions: list[Action]
    last_tool_result: ToolResult | None
    step_retries: int
    rollbacks: int
    escalated: bool
    escalation_reason: EscalationReason | None
    next_node: str
    visited_nodes: list[str]
    done: bool
    operator_override: bool
    operator_delay_total_s: float
    trace_events: list[TraceEvent]


def append_trace(
    state: AgentState,
    node: str,
    event_type: str,
    payload: dict[str, Any] | None = None,
) -> list[TraceEvent]:
    """Return updated trace event list with one new TraceEvent appended."""
    events = list(state.get("trace_events", []))
    events.append(
        TraceEvent(
            episode_id=state.get("episode_id", "unknown"),
            time_s=float(state.get("time_s", 0.0)),
            node=node,
            event_type=event_type,
            payload=dict(payload or {}),
        )
    )
    return events


def write_trace_jsonl(events: list[TraceEvent], path: str | Path) -> None:
    """Persist a sequence of TraceEvent records as one JSON object per line."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [event.model_dump_json() for event in events]
    out_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
