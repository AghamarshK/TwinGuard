"""End-to-end tests for the LangGraph recovery agent, proposers, rollback, and tracing."""

from pathlib import Path

import pytest

from twinguard.agent.checkpoints import create_checkpoint, execute_rollback
from twinguard.agent.graph import run_agent_episode
from twinguard.agent.state import AgentConfig, write_trace_jsonl
from twinguard.grid.pandapower_backend import PandapowerBackend
from twinguard.planners.heuristic import HeuristicProposer
from twinguard.planners.llm import LLMProposer
from twinguard.planners.noisy import NoisyProposer, NoisyProposerConfig
from twinguard.scenarios.faults import ALL_FAULT_TYPES, FaultType, apply_fault_to_plant
from twinguard.scenarios.sampler import sample_scenario
from twinguard.schemas import (
    Action,
    BeliefState,
    Diagnosis,
    FaultHypothesis,
    SwitchBelief,
    ToolResult,
)
from twinguard.seeding import derive_seed
from twinguard.sim.plant import Plant
from twinguard.telemetry.injectors import FaultInjectionConfig
from twinguard.telemetry.tools import SimulatedToolLayer, ToolLayer
from twinguard.twin.mismatch import MismatchConfig, sample_perturbation
from twinguard.twin.twin import DigitalTwin
from twinguard.twin.verifier import SequentialVerifier


def _build_episode_deps(seed: int, fault_type: FaultType):
    scenario = sample_scenario(seed=seed, fault_type=fault_type)
    plant = Plant(backend=PandapowerBackend(), network_config=scenario.network_config)
    apply_fault_to_plant(plant, scenario.fault)
    tools = SimulatedToolLayer(
        plant=plant,
        fault_config=FaultInjectionConfig(level="none"),
        sensor_seed=derive_seed(seed, "sensors"),
        tool_seed=derive_seed(seed, "tools"),
    )
    pert = sample_perturbation(MismatchConfig(scale=1.0), seed=derive_seed(seed, "mismatch"))
    twin = DigitalTwin(
        backend=PandapowerBackend(),
        base_config=scenario.network_config,
        perturbation=pert,
        seed=seed,
    )
    verifier = SequentialVerifier(twin)
    return scenario, plant, tools, verifier


@pytest.mark.parametrize("fault_type", ALL_FAULT_TYPES)
def test_agent_completes_all_fault_types_with_heuristic(
    fault_type: FaultType, tmp_path: Path
) -> None:
    """Agent reaches Done or Escalate on every fault type and writes a replayable JSONL trace."""
    scenario, _, tools, verifier = _build_episode_deps(seed=15, fault_type=fault_type)
    state = run_agent_episode(
        episode_id=scenario.scenario_id,
        tools=tools,
        proposer=HeuristicProposer(),
        verifier=verifier,
        config=AgentConfig(),
    )
    assert state["done"] is True
    assert state["visited_nodes"][-1] in ("Done", "Escalate")
    assert "Observe" in state["visited_nodes"]
    assert "Estimate" in state["visited_nodes"]
    assert "Diagnose" in state["visited_nodes"]
    assert "Propose" in state["visited_nodes"]
    assert "Verify" in state["visited_nodes"]
    assert len(state["trace_events"]) == len(state["visited_nodes"])

    trace_path = tmp_path / f"{scenario.scenario_id}.jsonl"
    write_trace_jsonl(state["trace_events"], trace_path)
    lines = trace_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == len(state["trace_events"])


def test_agent_completes_with_noisy_and_llm_proposers(tmp_path: Path) -> None:
    """Both NoisyProposer and cached LLMProposer complete episodes end to end."""
    scenario, _, tools, verifier = _build_episode_deps(seed=19, fault_type="line_fault")
    noisy = NoisyProposer(seed=99, config=NoisyProposerConfig(wrong_tie_prob=0.5))
    s_noisy = run_agent_episode(
        episode_id="ep_noisy",
        tools=tools,
        proposer=noisy,
        verifier=verifier,
        config=AgentConfig(),
    )
    assert s_noisy["done"] is True
    assert s_noisy["visited_nodes"][-1] in ("Done", "Escalate")

    _, _, tools_llm, verifier_llm = _build_episode_deps(seed=19, fault_type="pv_trip")
    llm = LLMProposer(cache_dir=tmp_path / "llm_cache")
    s_llm = run_agent_episode(
        episode_id="ep_llm",
        tools=tools_llm,
        proposer=llm,
        verifier=verifier_llm,
        config=AgentConfig(),
    )
    assert s_llm["done"] is True
    assert s_llm["visited_nodes"][-1] in ("Done", "Escalate")
    assert any((tmp_path / "llm_cache").glob("*.json"))


def test_llm_proposer_rejects_and_logs_malformed_output(tmp_path: Path) -> None:
    """Malformed LLM JSON is rejected, logged, and replaced with a validated fallback Plan."""
    llm = LLMProposer(
        model_name="bad-stub",
        cache_dir=tmp_path / "cache",
        completion_fn=lambda _: "{not valid json",
    )
    belief = BeliefState(time_s=0.0, battery_soc=0.65)
    diag = Diagnosis(hypotheses=[FaultHypothesis(fault_element="pv_1", confidence=0.9)])
    plan = llm.propose(belief, diag)
    assert plan.source == "llm"
    assert len(plan.actions) >= 1
    assert len(llm.malformed_outputs) == 1


class _MockRollbackTools(ToolLayer):
    def __init__(self, fail_rollback: bool) -> None:
        self.fail_rollback = fail_rollback
        self.last_switch: tuple[str, bool] | None = None

    def read_telemetry(self) -> ToolResult:
        return ToolResult(ok=True, acknowledged=True, latency_s=0.1)

    def run_diagnosis(self) -> ToolResult:
        return ToolResult(ok=True, acknowledged=True, latency_s=0.1)

    def get_switch_status(self, switch_id: str) -> ToolResult:
        return ToolResult(ok=True, acknowledged=True, latency_s=0.1, data={"closed": False})

    def operate_switch(self, switch_id: str, close: bool) -> ToolResult:
        self.last_switch = (switch_id, close)
        if self.fail_rollback:
            return ToolResult(ok=False, acknowledged=False, latency_s=0.1, error="stuck_switch")
        return ToolResult(ok=True, acknowledged=True, latency_s=0.1)

    def set_dispatch(self, device_id: str, p_mw: float) -> ToolResult:
        return ToolResult(ok=True, acknowledged=True, latency_s=0.1)

    def shed_load(self, load_id: str, fraction: float) -> ToolResult:
        return ToolResult(ok=True, acknowledged=True, latency_s=0.1)


def test_rollback_succeeds_and_failure_reports_false() -> None:
    """Inverse switch rollback restores prior state; failed inverse reports ok=False."""
    belief = BeliefState(
        time_s=5.0,
        switch_status={"sw_tie_1": SwitchBelief(closed=False, confidence=1.0)},
        battery_soc=0.65,
    )
    ckpt = create_checkpoint("ckpt_001", belief, executed_steps=[])
    action = Action(kind="switch", target_id="sw_tie_1", value=True, reason="Close tie.")

    good_tools = _MockRollbackTools(fail_rollback=False)
    ok_good, _ = execute_rollback(good_tools, action, ckpt)
    assert ok_good is True
    assert good_tools.last_switch == ("sw_tie_1", False)

    bad_tools = _MockRollbackTools(fail_rollback=True)
    ok_bad, res_bad = execute_rollback(bad_tools, action, ckpt)
    assert ok_bad is False
    assert res_bad is not None and res_bad.error == "stuck_switch"
