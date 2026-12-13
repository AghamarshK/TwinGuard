"""B1 rule-based restoration baseline: fixed priority procedure without verification."""

from twinguard.schemas import Action
from twinguard.telemetry.tools import ToolLayer


def run_rule_based_baseline(tools: ToolLayer) -> tuple[list[Action], float]:
    """Execute the fixed B1 priority procedure through the tool layer only."""
    diag = tools.run_diagnosis()
    suspected = diag.data.get("suspected_elements", []) if diag.ok else []
    target = suspected[0] if suspected else None
    executed: list[Action] = []
    elapsed_s = diag.latency_s

    if target == "sw_line_5":
        res = tools.operate_switch("sw_tie_1", close=True)
        executed.append(
            Action(kind="switch", target_id="sw_tie_1", value=True, reason="B1: close nearest tie.")
        )
        elapsed_s += res.latency_s
    elif target == "sw_line_10":
        res = tools.operate_switch("sw_tie_2", close=True)
        executed.append(
            Action(kind="switch", target_id="sw_tie_2", value=True, reason="B1: close nearest tie.")
        )
        elapsed_s += res.latency_s
    elif target == "sw_line_28":
        res = tools.operate_switch("sw_tie_3", close=True)
        executed.append(
            Action(kind="switch", target_id="sw_tie_3", value=True, reason="B1: close nearest tie.")
        )
        elapsed_s += res.latency_s
    elif target and target.startswith("pv_"):
        res = tools.set_dispatch("bess_1", p_mw=0.80)
        executed.append(
            Action(kind="dispatch", target_id="bess_1", value=0.80, reason="B1: battery backup.")
        )
        elapsed_s += res.latency_s
    else:
        res = tools.set_dispatch("bess_1", p_mw=0.50)
        executed.append(
            Action(kind="dispatch", target_id="bess_1", value=0.50, reason="B1: island hold.")
        )
        elapsed_s += res.latency_s

    return executed, elapsed_s
