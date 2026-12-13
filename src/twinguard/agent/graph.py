"""LangGraph workflow builder and episode runner for TwinGuard."""

from langgraph.graph import END, START, StateGraph

from twinguard.agent.nodes import AgentDeps, make_nodes
from twinguard.agent.operator import SimulatedOperator
from twinguard.agent.state import AgentConfig, AgentState
from twinguard.planners.base import Proposer
from twinguard.telemetry.tools import ToolLayer
from twinguard.twin.verifier import Verifier

NODE_NAMES: tuple[str, ...] = (
    "Observe",
    "Estimate",
    "Diagnose",
    "Propose",
    "Verify",
    "Checkpoint",
    "Execute",
    "Confirm",
    "Retry",
    "Rollback",
    "Escalate",
    "Done",
)


def _route(state: AgentState) -> str:
    return state.get("next_node", "Done")


def build_agent_graph(deps: AgentDeps):
    """Compile the TwinGuard 12-node LangGraph state machine."""
    graph = StateGraph(AgentState)
    nodes = make_nodes(deps)
    for name in NODE_NAMES:
        graph.add_node(name, nodes[name])

    graph.add_edge(START, "Observe")
    graph.add_edge("Observe", "Estimate")
    graph.add_conditional_edges(
        "Estimate", _route, {"Observe": "Observe", "Diagnose": "Diagnose", "Escalate": "Escalate"}
    )
    graph.add_conditional_edges("Diagnose", _route, {"Propose": "Propose", "Escalate": "Escalate"})
    graph.add_conditional_edges(
        "Propose", _route, {"Verify": "Verify", "Checkpoint": "Checkpoint", "Execute": "Execute"}
    )
    graph.add_conditional_edges(
        "Verify",
        _route,
        {
            "Checkpoint": "Checkpoint",
            "Execute": "Execute",
            "Propose": "Propose",
            "Escalate": "Escalate",
        },
    )
    graph.add_edge("Checkpoint", "Execute")
    graph.add_conditional_edges("Execute", _route, {"Confirm": "Confirm", "Done": "Done"})
    graph.add_conditional_edges(
        "Confirm",
        _route,
        {
            "Retry": "Retry",
            "Rollback": "Rollback",
            "Checkpoint": "Checkpoint",
            "Execute": "Execute",
            "Escalate": "Escalate",
            "Done": "Done",
        },
    )
    graph.add_edge("Retry", "Execute")
    graph.add_conditional_edges(
        "Rollback", _route, {"Propose": "Propose", "Escalate": "Escalate", "Done": "Done"}
    )
    graph.add_edge("Escalate", END)
    graph.add_edge("Done", END)
    return graph.compile()


def run_agent_episode(
    episode_id: str,
    tools: ToolLayer,
    proposer: Proposer,
    verifier: Verifier,
    config: AgentConfig | None = None,
) -> AgentState:
    """Execute one complete recovery episode through the compiled LangGraph agent."""
    cfg = config or AgentConfig()
    deps = AgentDeps(
        tools=tools,
        proposer=proposer,
        verifier=verifier,
        config=cfg,
        operator=SimulatedOperator(delay_s=cfg.operator_delay_s),
    )
    app = build_agent_graph(deps)
    initial_state: AgentState = {
        "episode_id": episode_id,
        "time_s": 0.0,
        "telemetry_reads": [],
        "diagnostic_result": None,
        "rereads": 0,
        "belief": None,
        "diagnosis": None,
        "proposal_count": 0,
        "current_plan": None,
        "step_index": 0,
        "verify_result": None,
        "verifier_feedback": None,
        "checkpoints": [],
        "executed_actions": [],
        "last_tool_result": None,
        "step_retries": 0,
        "rollbacks": 0,
        "escalated": False,
        "escalation_reason": None,
        "next_node": "Observe",
        "visited_nodes": [],
        "done": False,
        "operator_delay_total_s": 0.0,
        "trace_events": [],
    }
    return app.invoke(initial_state, config={"recursion_limit": 80})
