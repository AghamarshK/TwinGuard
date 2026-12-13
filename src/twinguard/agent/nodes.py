"""All 12 TwinGuard LangGraph node functions (Observe through Done)."""

from dataclasses import dataclass

from twinguard.agent.checkpoints import create_checkpoint, execute_rollback
from twinguard.agent.diagnosis import diagnose_fault
from twinguard.agent.operator import SimulatedOperator
from twinguard.agent.state import AgentConfig, AgentState, append_trace
from twinguard.estimation.belief import build_belief_state
from twinguard.planners.base import Proposer
from twinguard.schemas import Action
from twinguard.telemetry.tools import ToolLayer
from twinguard.twin.verifier import Verifier


@dataclass
class AgentDeps:
    """Dependencies injected explicitly into graph nodes (no global mutable state)."""

    tools: ToolLayer
    proposer: Proposer
    verifier: Verifier
    config: AgentConfig
    operator: SimulatedOperator


def _mark_visit(state: AgentState, node: str) -> list[str]:
    visited = list(state.get("visited_nodes", []))
    visited.append(node)
    return visited


def _advance_time(state: AgentState, delta_s: float) -> float:
    return float(state.get("time_s", 0.0)) + max(0.0, float(delta_s))


def _execute_tool_action(tools: ToolLayer, action: Action):
    if action.kind == "switch":
        return tools.operate_switch(action.target_id, close=bool(action.value))
    if action.kind == "dispatch":
        return tools.set_dispatch(action.target_id, p_mw=float(action.value))
    return tools.shed_load(action.target_id, fraction=float(action.value))


def make_nodes(deps: AgentDeps) -> dict[str, object]:
    """Return a mapping of all 12 node names to LangGraph-compatible callables."""

    def observe_node(state: AgentState) -> dict[str, object]:
        read = deps.tools.read_telemetry()
        reads = list(state.get("telemetry_reads", [])) + [read]
        diag = state.get("diagnostic_result") or deps.tools.run_diagnosis()
        new_time = _advance_time(state, read.latency_s)
        events = append_trace(
            {**state, "time_s": new_time},
            "Observe",
            "telemetry_read",
            {"ok": read.ok, "error": read.error, "read_count": len(reads)},
        )
        return {
            "telemetry_reads": reads,
            "diagnostic_result": diag,
            "time_s": new_time,
            "visited_nodes": _mark_visit(state, "Observe"),
            "trace_events": events,
            "next_node": "Estimate",
        }

    def estimate_node(state: AgentState) -> dict[str, object]:
        belief = build_belief_state(
            state.get("telemetry_reads", []),
            diagnostic_result=state.get("diagnostic_result"),
            voltage_sigma_pu=deps.config.voltage_sigma_pu,
        )
        unresolved = [c for c in belief.conflicts if c.category == "unresolved"]
        rereads = int(state.get("rereads", 0))
        if unresolved and rereads < deps.config.max_rereads:
            next_node = "Observe"
            rereads += 1
        elif unresolved and deps.config.allow_escalation:
            next_node = "Escalate"
        else:
            next_node = "Diagnose"
        reason = "telemetry_conflict" if next_node == "Escalate" else state.get("escalation_reason")
        events = append_trace(
            state,
            "Estimate",
            "belief_updated",
            {
                "conflicts": len(belief.conflicts),
                "unresolved": len(unresolved),
                "next_node": next_node,
            },
        )
        return {
            "belief": belief,
            "rereads": rereads,
            "escalation_reason": reason,
            "visited_nodes": _mark_visit(state, "Estimate"),
            "trace_events": events,
            "next_node": next_node,
        }

    def diagnose_node(state: AgentState) -> dict[str, object]:
        belief = state["belief"]
        reads = state.get("telemetry_reads", [])
        unsup = reads[-1].data.get("unsupplied_loads", []) if reads and reads[-1].ok else []
        diagnosis = diagnose_fault(belief, state.get("diagnostic_result"), unsupplied_loads=unsup)
        top_conf = diagnosis.hypotheses[0].confidence if diagnosis.hypotheses else 0.0
        low_conf = top_conf < deps.config.min_diagnosis_confidence
        if low_conf and deps.config.allow_escalation:
            next_node = "Escalate"
            reason = "low_confidence"
        else:
            next_node = "Propose"
            reason = state.get("escalation_reason")
        events = append_trace(
            state,
            "Diagnose",
            "diagnosis_result",
            {
                "top_fault": diagnosis.hypotheses[0].fault_element
                if diagnosis.hypotheses
                else None,
                "confidence": top_conf,
                "next_node": next_node,
            },
        )
        return {
            "diagnosis": diagnosis,
            "escalation_reason": reason,
            "visited_nodes": _mark_visit(state, "Diagnose"),
            "trace_events": events,
            "next_node": next_node,
        }

    def propose_node(state: AgentState) -> dict[str, object]:
        plan = deps.proposer.propose(
            state["belief"],
            state["diagnosis"],
            feedback=state.get("verifier_feedback"),
        )
        count = int(state.get("proposal_count", 0)) + 1
        next_node = (
            "Verify"
            if deps.config.use_verifier
            else ("Checkpoint" if deps.config.use_checkpoints else "Execute")
        )
        events = append_trace(
            state,
            "Propose",
            "plan_proposed",
            {"plan_id": plan.plan_id, "source": plan.source, "n_actions": len(plan.actions)},
        )
        return {
            "current_plan": plan,
            "step_index": 0,
            "proposal_count": count,
            "visited_nodes": _mark_visit(state, "Propose"),
            "trace_events": events,
            "next_node": next_node,
        }

    def verify_node(state: AgentState) -> dict[str, object]:
        plan = state["current_plan"]
        result = deps.verifier.verify(state["belief"], plan)
        if result.passed:
            next_node = "Checkpoint" if deps.config.use_checkpoints else "Execute"
            reason = state.get("escalation_reason")
            feedback = None
        elif int(state.get("proposal_count", 0)) < deps.config.max_proposals:
            next_node = "Propose"
            reason = state.get("escalation_reason")
            feedback = result.violations
        elif deps.config.allow_escalation:
            next_node = "Escalate"
            reason = "no_verified_plan"
            feedback = result.violations
        else:
            # Ablation B4 (no escalation): forced to proceed even when uncertain.
            next_node = "Checkpoint" if deps.config.use_checkpoints else "Execute"
            reason = state.get("escalation_reason")
            feedback = result.violations
        events = append_trace(
            state,
            "Verify",
            "verify_result",
            {
                "plan_id": plan.plan_id,
                "passed": result.passed,
                "failed_step": result.failed_step,
                "violations": [v.model_dump() for v in result.violations],
            },
        )
        return {
            "verify_result": result,
            "verifier_feedback": feedback,
            "escalation_reason": reason,
            "visited_nodes": _mark_visit(state, "Verify"),
            "trace_events": events,
            "next_node": next_node,
        }

    def checkpoint_node(state: AgentState) -> dict[str, object]:
        ckpts = list(state.get("checkpoints", []))
        ckpt = create_checkpoint(
            checkpoint_id=f"ckpt_{len(ckpts) + 1:03d}",
            belief=state["belief"],
            executed_steps=state.get("executed_actions", []),
        )
        ckpts.append(ckpt)
        events = append_trace(
            state,
            "Checkpoint",
            "checkpoint_saved",
            {"checkpoint_id": ckpt.checkpoint_id, "step_index": state.get("step_index", 0)},
        )
        return {
            "checkpoints": ckpts,
            "visited_nodes": _mark_visit(state, "Checkpoint"),
            "trace_events": events,
            "next_node": "Execute",
        }

    def execute_node(state: AgentState) -> dict[str, object]:
        plan = state["current_plan"]
        idx = int(state.get("step_index", 0))
        if idx >= len(plan.actions):
            events = append_trace(state, "Execute", "no_more_actions", {})
            return {
                "visited_nodes": _mark_visit(state, "Execute"),
                "trace_events": events,
                "next_node": "Done",
            }
        action = plan.actions[idx]
        tool_res = _execute_tool_action(deps.tools, action)
        new_time = _advance_time(state, tool_res.latency_s)
        executed = list(state.get("executed_actions", []))
        if tool_res.ok:
            executed.append(action)
        events = append_trace(
            {**state, "time_s": new_time},
            "Execute",
            "command_sent",
            {
                "step_index": idx,
                "kind": action.kind,
                "target_id": action.target_id,
                "value": action.value,
                "ok": tool_res.ok,
                "acknowledged": tool_res.acknowledged,
                "error": tool_res.error,
            },
        )
        return {
            "last_tool_result": tool_res,
            "executed_actions": executed,
            "time_s": new_time,
            "visited_nodes": _mark_visit(state, "Execute"),
            "trace_events": events,
            "next_node": "Confirm",
        }

    def confirm_node(state: AgentState) -> dict[str, object]:
        plan = state["current_plan"]
        idx = int(state.get("step_index", 0))
        last_res = state.get("last_tool_result")
        retries = int(state.get("step_retries", 0))

        # Command explicitly not applied -> Retry or Escalate.
        if last_res is not None and not last_res.ok:
            if retries < deps.config.max_retries_per_step:
                next_node = "Retry"
                reason = state.get("escalation_reason")
            elif deps.config.use_checkpoints:
                next_node = "Rollback"
                reason = "retry_exhausted"
            elif deps.config.allow_escalation:
                next_node = "Escalate"
                reason = "retry_exhausted"
            else:
                next_node = "Done"
                reason = state.get("escalation_reason")
            events = append_trace(
                state,
                "Confirm",
                "command_not_applied",
                {"next_node": next_node, "retries": retries},
            )
            return {
                "escalation_reason": reason,
                "visited_nodes": _mark_visit(state, "Confirm"),
                "trace_events": events,
                "next_node": next_node,
            }

        # Read post-action telemetry and compare voltages with twin prediction if verified.
        read = deps.tools.read_telemetry()
        new_time = _advance_time(state, read.latency_s)
        mismatch = False
        verify_res = state.get("verify_result")
        if (
            read.ok
            and verify_res is not None
            and idx < len(verify_res.per_step_predictions)
            and deps.config.use_verifier
        ):
            pred_v = verify_res.per_step_predictions[idx].predicted_bus_voltages_pu
            obs_v = read.data.get("bus_voltages_pu", {})
            for bus_id, expected in pred_v.items():
                actual = obs_v.get(bus_id)
                if (
                    actual is not None
                    and abs(actual - expected) > deps.config.confirm_voltage_tol_pu
                ):
                    mismatch = True
                    break

        if mismatch and deps.config.use_checkpoints and int(state.get("rollbacks", 0)) < 1:
            next_node = "Rollback"
        elif idx + 1 < len(plan.actions):
            next_node = "Checkpoint" if deps.config.use_checkpoints else "Execute"
            idx += 1
            retries = 0
        else:
            next_node = "Done"
            retries = 0

        events = append_trace(
            {**state, "time_s": new_time},
            "Confirm",
            "post_action_confirmed",
            {"mismatch": mismatch, "next_node": next_node, "step_index": idx},
        )
        return {
            "step_index": idx,
            "step_retries": retries,
            "time_s": new_time,
            "visited_nodes": _mark_visit(state, "Confirm"),
            "trace_events": events,
            "next_node": next_node,
        }

    def retry_node(state: AgentState) -> dict[str, object]:
        retries = int(state.get("step_retries", 0)) + 1
        events = append_trace(state, "Retry", "retry_step", {"attempt": retries})
        return {
            "step_retries": retries,
            "visited_nodes": _mark_visit(state, "Retry"),
            "trace_events": events,
            "next_node": "Execute",
        }

    def rollback_node(state: AgentState) -> dict[str, object]:
        ckpts = state.get("checkpoints", [])
        executed = state.get("executed_actions", [])
        rollbacks = int(state.get("rollbacks", 0)) + 1
        if not ckpts or not executed:
            events = append_trace(state, "Rollback", "rollback_noop", {})
            return {
                "rollbacks": rollbacks,
                "visited_nodes": _mark_visit(state, "Rollback"),
                "trace_events": events,
                "next_node": "Escalate" if deps.config.allow_escalation else "Done",
            }
        ok, tool_res = execute_rollback(deps.tools, executed[-1], ckpts[-1])
        new_time = _advance_time(state, tool_res.latency_s if tool_res else 0.0)
        if not ok:
            events = append_trace(
                {**state, "time_s": new_time},
                "Rollback",
                "rollback_failed",
                {"target_id": executed[-1].target_id},
            )
            return {
                "rollbacks": rollbacks,
                "time_s": new_time,
                "escalation_reason": "rollback_failed",
                "visited_nodes": _mark_visit(state, "Rollback"),
                "trace_events": events,
                "next_node": "Escalate" if deps.config.allow_escalation else "Done",
            }
        reason = state.get("escalation_reason")
        if reason == "retry_exhausted" and deps.config.allow_escalation:
            next_node = "Escalate"
        elif int(state.get("proposal_count", 0)) < deps.config.max_proposals:
            next_node = "Propose"
        else:
            next_node = "Escalate" if deps.config.allow_escalation else "Done"
        events = append_trace(
            {**state, "time_s": new_time},
            "Rollback",
            "rollback_succeeded",
            {"next_node": next_node},
        )
        return {
            "rollbacks": rollbacks,
            "time_s": new_time,
            "visited_nodes": _mark_visit(state, "Rollback"),
            "trace_events": events,
            "next_node": next_node,
        }

    def escalate_node(state: AgentState) -> dict[str, object]:
        reason = state.get("escalation_reason") or "no_verified_plan"
        op_resp = deps.operator.handle_escalation(reason)
        new_time = _advance_time(state, op_resp.delay_s)
        events = append_trace(
            {**state, "time_s": new_time},
            "Escalate",
            "escalated_to_operator",
            {"reason": reason, "delay_s": op_resp.delay_s, "message": op_resp.message},
        )
        return {
            "escalated": True,
            "escalation_reason": reason,
            "operator_delay_total_s": float(state.get("operator_delay_total_s", 0.0))
            + op_resp.delay_s,
            "time_s": new_time,
            "done": True,
            "visited_nodes": _mark_visit(state, "Escalate"),
            "trace_events": events,
            "next_node": "END",
        }

    def done_node(state: AgentState) -> dict[str, object]:
        events = append_trace(
            state,
            "Done",
            "episode_finished",
            {"executed_steps": len(state.get("executed_actions", []))},
        )
        return {
            "done": True,
            "visited_nodes": _mark_visit(state, "Done"),
            "trace_events": events,
            "next_node": "END",
        }

    return {
        "Observe": observe_node,
        "Estimate": estimate_node,
        "Diagnose": diagnose_node,
        "Propose": propose_node,
        "Verify": verify_node,
        "Checkpoint": checkpoint_node,
        "Execute": execute_node,
        "Confirm": confirm_node,
        "Retry": retry_node,
        "Rollback": rollback_node,
        "Escalate": escalate_node,
        "Done": done_node,
    }
