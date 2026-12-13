"""Tests for Pydantic schemas and lossless JSON round-tripping."""

import pytest
from pydantic import ValidationError

from twinguard.schemas import (
    Action,
    BeliefState,
    Checkpoint,
    Conflict,
    Diagnosis,
    EpisodeResult,
    FaultHypothesis,
    Plan,
    StepPrediction,
    SwitchBelief,
    ToolResult,
    TraceEvent,
    VerifierConfusionCounts,
    VerifyResult,
    Violation,
)


def _sample_action() -> Action:
    return Action(
        kind="switch",
        target_id="sw_tie_1",
        value=True,
        reason="Close tie switch to restore bus_14.",
    )


def _sample_belief() -> BeliefState:
    return BeliefState(
        time_s=12.5,
        switch_status={"sw_tie_1": SwitchBelief(closed=False, confidence=0.92)},
        estimated_bus_voltages_pu={"bus_1": 1.0, "bus_14": 0.94},
        estimated_flows_mw={"line_1": 0.45},
        battery_soc=0.65,
        conflicts=[
            Conflict(
                kind="switch_flow_mismatch",
                element_id="sw_tie_1",
                category="unresolved",
                details="Switch reported open but flow is 0.45 MW.",
            )
        ],
        suspected_bad_sensors=["sensor_v_bus_14"],
    )


@pytest.mark.parametrize(
    "instance",
    [
        _sample_action(),
        Plan(
            plan_id="plan_001",
            actions=[_sample_action()],
            expected_restored_load_mw=1.25,
            source="heuristic",
        ),
        ToolResult(
            ok=True,
            acknowledged=True,
            data={"bus_1": 1.0},
            latency_s=0.15,
            error=None,
        ),
        _sample_belief(),
        Diagnosis(
            hypotheses=[FaultHypothesis(fault_element="line_5", confidence=0.88)],
            affected_loads=["load_12", "load_14"],
        ),
        Violation(kind="voltage", element_id="bus_14", value=0.93, limit=0.95),
        StepPrediction(
            step_index=0,
            action=_sample_action(),
            passed=False,
            violations=[Violation(kind="voltage", element_id="bus_14", value=0.93, limit=0.95)],
            predicted_bus_voltages_pu={"bus_14": 0.93},
            predicted_restored_load_mw=0.8,
            min_margin=-0.02,
        ),
        VerifyResult(
            passed=False,
            failed_step=0,
            violations=[Violation(kind="voltage", element_id="bus_14", value=0.93, limit=0.95)],
            predicted_restored_load_mw=0.8,
            min_margin=-0.02,
            per_step_predictions=[
                StepPrediction(
                    step_index=0,
                    action=_sample_action(),
                    passed=False,
                    violations=[
                        Violation(kind="voltage", element_id="bus_14", value=0.93, limit=0.95)
                    ],
                    predicted_bus_voltages_pu={"bus_14": 0.93},
                    predicted_restored_load_mw=0.8,
                    min_margin=-0.02,
                )
            ],
        ),
        Checkpoint(
            checkpoint_id="ckpt_001",
            time_s=12.5,
            belief_snapshot=_sample_belief(),
            topology={"sw_tie_1": False},
            dispatch_mw={"bess_1": 0.5},
            executed_steps=[_sample_action()],
        ),
        TraceEvent(
            episode_id="ep_0001",
            time_s=12.5,
            node="Verify",
            event_type="verify_result",
            payload={
                "plan_id": "plan_001",
                "passed": False,
                "failed_step": 0,
                "violations": [
                    {"kind": "voltage", "element_id": "bus_14", "value": 0.93, "limit": 0.95}
                ],
            },
        ),
        EpisodeResult(
            scenario_id="scen_line_fault_01",
            system_id="B5",
            seed=42,
            restored_load_fraction=0.95,
            energy_not_served_mwh=0.12,
            time_to_90_s=45.0,
            unsafe_actions=0,
            infeasible_actions=0,
            rollbacks=1,
            escalated=False,
            escalation_reason=None,
            verifier_confusion=VerifierConfusionCounts(
                true_positives=2,
                false_positives=1,
                true_negatives=5,
                false_negatives=0,
            ),
            config_hash="abc123",
        ),
    ],
)
def test_schema_json_round_trip(instance: object) -> None:
    """Every schema must serialize to JSON and deserialize back identically."""
    model_cls = type(instance)
    raw_json = instance.model_dump_json()
    restored = model_cls.model_validate_json(raw_json)
    assert restored == instance


def test_action_rejects_unknown_kind() -> None:
    """Action kind must be one of switch, dispatch, or shed."""
    with pytest.raises(ValidationError):
        Action(kind="reboot", target_id="bus_1", value=1.0, reason="Invalid kind.")


def test_plan_rejects_extra_fields() -> None:
    """Schemas forbid unexpected extra fields to catch typos at boundaries."""
    with pytest.raises(ValidationError):
        Plan(
            plan_id="p1",
            actions=[],
            expected_restored_load_mw=0.0,
            source="heuristic",
            unexpected="oops",
        )


def test_belief_state_validates_soc_bounds() -> None:
    """Battery SoC must stay within [0, 1]."""
    with pytest.raises(ValidationError):
        BeliefState(time_s=0.0, battery_soc=1.5)


def test_episode_result_validates_escalation_reason() -> None:
    """Escalation reason must match the documented taxonomy."""
    with pytest.raises(ValidationError):
        EpisodeResult(
            scenario_id="s1",
            system_id="B5",
            seed=1,
            restored_load_fraction=0.5,
            energy_not_served_mwh=1.0,
            time_to_90_s=600.0,
            unsafe_actions=0,
            infeasible_actions=0,
            rollbacks=0,
            escalated=True,
            escalation_reason="unknown_reason",
        )
