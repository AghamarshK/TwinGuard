"""Checkpoint creation, inverse-command generation, and rollback execution."""

from twinguard.schemas import Action, BeliefState, Checkpoint, ToolResult
from twinguard.telemetry.tools import ToolLayer


def create_checkpoint(
    checkpoint_id: str,
    belief: BeliefState,
    executed_steps: list[Action],
) -> Checkpoint:
    """Capture a pre-action Checkpoint from the current belief state."""
    topology = {sw_id: sb.closed for sw_id, sb in belief.switch_status.items()}
    return Checkpoint(
        checkpoint_id=checkpoint_id,
        time_s=belief.time_s,
        belief_snapshot=belief.model_copy(deep=True),
        topology=topology,
        dispatch_mw={},
        executed_steps=[a.model_copy(deep=True) for a in executed_steps],
    )


def inverse_action(action: Action, checkpoint: Checkpoint) -> Action | None:
    """Construct the inverse command restoring target state from checkpoint."""
    if action.kind == "switch":
        prev_closed = checkpoint.topology.get(action.target_id, not bool(action.value))
        return Action(
            kind="switch",
            target_id=action.target_id,
            value=prev_closed,
            reason=f"Rollback {action.target_id} to {'closed' if prev_closed else 'open'}.",
        )
    if action.kind == "shed":
        return Action(
            kind="shed",
            target_id=action.target_id,
            value=0.0,
            reason=f"Rollback load shed on {action.target_id}.",
        )
    if action.kind == "dispatch":
        prev_mw = checkpoint.dispatch_mw.get(action.target_id, 0.50)
        return Action(
            kind="dispatch",
            target_id=action.target_id,
            value=prev_mw,
            reason=f"Rollback dispatch on {action.target_id} to {prev_mw:.3f} MW.",
        )
    return None


def execute_rollback(
    tools: ToolLayer,
    action: Action,
    checkpoint: Checkpoint,
) -> tuple[bool, ToolResult | None]:
    """Execute the inverse command through the tool layer; return (success, tool_result)."""
    inv = inverse_action(action, checkpoint)
    if inv is None:
        return False, None
    if inv.kind == "switch":
        res = tools.operate_switch(inv.target_id, close=bool(inv.value))
    elif inv.kind == "shed":
        res = tools.shed_load(inv.target_id, fraction=float(inv.value))
    elif inv.kind == "dispatch":
        res = tools.set_dispatch(inv.target_id, p_mw=float(inv.value))
    else:
        return False, None
    return bool(res.ok and res.acknowledged), res
