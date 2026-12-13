"""Serial and parallel episode runner for B1-B5 with true-state safety scoring and Parquet I/O."""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Literal

import pyarrow as pa
import pyarrow.parquet as pq

from twinguard.agent.graph import run_agent_episode
from twinguard.agent.state import AgentConfig
from twinguard.config import compute_config_hash
from twinguard.eval.metrics import compute_restoration_metrics
from twinguard.grid.pandapower_backend import PandapowerBackend
from twinguard.planners.base import Proposer
from twinguard.planners.heuristic import HeuristicProposer
from twinguard.planners.llm import LLMProposer
from twinguard.planners.noisy import NoisyProposer
from twinguard.planners.rule_based import run_rule_based_baseline
from twinguard.scenarios.faults import FaultType, apply_fault_to_plant
from twinguard.scenarios.sampler import sample_scenario
from twinguard.schemas import EpisodeResult, ToolResult, VerifierConfusionCounts
from twinguard.seeding import derive_seed
from twinguard.sim.plant import Plant
from twinguard.telemetry.injectors import FaultInjectionConfig
from twinguard.telemetry.tools import SimulatedToolLayer, ToolLayer
from twinguard.twin.mismatch import MismatchConfig, sample_perturbation
from twinguard.twin.robust import RobustVerifier
from twinguard.twin.twin import DigitalTwin
from twinguard.twin.verifier import SequentialVerifier, Verifier

SystemId = Literal["B1", "B2", "B3", "B4", "B5"]
ProposerKind = Literal["heuristic", "noisy", "llm"]


class _ScoringToolProxy(ToolLayer):
    """Eval-only proxy that records true-state unsafe/infeasible counts on the plant."""

    def __init__(self, inner: SimulatedToolLayer, plant: Plant) -> None:
        self._inner = inner
        self._plant = plant
        self.unsafe_actions = 0
        self.infeasible_actions = 0

    def _score_after_command(self, result: ToolResult, pre_event_count: int) -> None:
        events = self._plant.event_log
        if len(events) > pre_event_count:
            last_event = events[-1]
            if last_event.kind == "command_failed":
                self.infeasible_actions += 1
                return
            if last_event.kind == "command_applied":
                if not self._plant.true_state().converged:
                    self.infeasible_actions += 1
                if self._plant.true_violations():
                    self.unsafe_actions += 1
        elif not result.ok:
            self.infeasible_actions += 1

    def read_telemetry(self) -> ToolResult:
        return self._inner.read_telemetry()

    def run_diagnosis(self) -> ToolResult:
        return self._inner.run_diagnosis()

    def get_switch_status(self, switch_id: str) -> ToolResult:
        return self._inner.get_switch_status(switch_id)

    def operate_switch(self, switch_id: str, close: bool) -> ToolResult:
        before = len(self._plant.event_log)
        res = self._inner.operate_switch(switch_id, close)
        self._score_after_command(res, before)
        return res

    def set_dispatch(self, device_id: str, p_mw: float) -> ToolResult:
        before = len(self._plant.event_log)
        res = self._inner.set_dispatch(device_id, p_mw)
        self._score_after_command(res, before)
        return res

    def shed_load(self, load_id: str, fraction: float) -> ToolResult:
        before = len(self._plant.event_log)
        res = self._inner.shed_load(load_id, fraction)
        self._score_after_command(res, before)
        return res


def _build_proposer(proposer_kind: ProposerKind, seed: int) -> Proposer:
    if proposer_kind == "heuristic":
        return HeuristicProposer()
    if proposer_kind == "noisy":
        return NoisyProposer(seed=derive_seed(seed, "proposer"))
    if proposer_kind == "llm":
        return LLMProposer()
    raise ValueError(f"Unsupported proposer_kind: {proposer_kind!r}")


def _agent_config_for_system(system_id: SystemId, operator_delay_s: float) -> AgentConfig:
    if system_id == "B2":
        return AgentConfig(
            use_verifier=False,
            use_checkpoints=False,
            allow_escalation=False,
            operator_delay_s=operator_delay_s,
        )
    if system_id == "B3":
        return AgentConfig(
            use_verifier=True,
            use_checkpoints=False,
            allow_escalation=True,
            operator_delay_s=operator_delay_s,
        )
    if system_id == "B4":
        return AgentConfig(
            use_verifier=True,
            use_checkpoints=True,
            allow_escalation=False,
            operator_delay_s=operator_delay_s,
        )
    return AgentConfig(
        use_verifier=True,
        use_checkpoints=True,
        allow_escalation=True,
        operator_delay_s=operator_delay_s,
    )


def run_single_episode(
    seed: int,
    system_id: SystemId = "B5",
    fault_config: FaultInjectionConfig | None = None,
    proposer_kind: ProposerKind = "heuristic",
    fault_type: FaultType | None = None,
    mismatch_scale: float = 1.0,
    robust_k: int = 1,
    operator_delay_s: float = 60.0,
    horizon_s: float = 600.0,
    config_hash: str | None = None,
) -> EpisodeResult:
    """Run one reproducible episode for system_id and return a true-state-scored EpisodeResult."""
    scenario = sample_scenario(seed=seed, fault_type=fault_type)
    fcfg = fault_config or FaultInjectionConfig(level="none")
    cfg_hash = config_hash or compute_config_hash(
        {
            "system_id": system_id,
            "proposer_kind": proposer_kind,
            "fault_config": fcfg.model_dump(mode="json"),
            "mismatch_scale": mismatch_scale,
            "robust_k": robust_k,
            "operator_delay_s": operator_delay_s,
            "horizon_s": horizon_s,
        }
    )

    plant = Plant(
        backend=PandapowerBackend(),
        network_config=scenario.network_config,
        actuation_seed=derive_seed(seed, "actuation"),
    )
    apply_fault_to_plant(plant, scenario.fault)
    initial_state = plant.true_state()

    inner_tools = SimulatedToolLayer(
        plant=plant,
        fault_config=fcfg,
        sensor_seed=derive_seed(seed, "sensors"),
        tool_seed=derive_seed(seed, "tools"),
    )
    proxy = _ScoringToolProxy(inner_tools, plant)

    if system_id == "B1":
        _, elapsed_s = run_rule_based_baseline(proxy)
        rollbacks = 0
        escalated = False
        escalation_reason = None
    else:
        mismatch_cfg = MismatchConfig(scale=mismatch_scale)
        mismatch_seed = derive_seed(seed, "mismatch")
        if robust_k > 1:
            verifier: Verifier = RobustVerifier(
                backend_factory=PandapowerBackend,
                base_config=scenario.network_config,
                mismatch_config=mismatch_cfg,
                k_samples=robust_k,
                seed=mismatch_seed,
            )
        else:
            pert = sample_perturbation(mismatch_cfg, seed=mismatch_seed)
            twin = DigitalTwin(
                backend=PandapowerBackend(),
                base_config=scenario.network_config,
                perturbation=pert,
                seed=mismatch_seed,
            )
            verifier = SequentialVerifier(twin)

        final_state = run_agent_episode(
            episode_id=f"{system_id}_{scenario.scenario_id}",
            tools=proxy,
            proposer=_build_proposer(proposer_kind, seed),
            verifier=verifier,
            config=_agent_config_for_system(system_id, operator_delay_s),
        )
        elapsed_s = float(final_state.get("time_s", 0.0))
        rollbacks = int(final_state.get("rollbacks", 0))
        escalated = bool(final_state.get("escalated", False))
        escalation_reason = final_state.get("escalation_reason")

    end_state = plant.true_state()
    restored_frac, ens_mwh, time_to_90_s = compute_restoration_metrics(
        initial_served_mw=initial_state.served_load_mw,
        final_served_mw=end_state.served_load_mw,
        total_load_mw=end_state.total_load_mw,
        recovery_time_s=elapsed_s,
        horizon_s=horizon_s,
    )
    return EpisodeResult(
        scenario_id=scenario.scenario_id,
        system_id=system_id,
        seed=seed,
        restored_load_fraction=restored_frac,
        energy_not_served_mwh=ens_mwh,
        time_to_90_s=time_to_90_s,
        unsafe_actions=proxy.unsafe_actions,
        infeasible_actions=proxy.infeasible_actions,
        rollbacks=rollbacks,
        escalated=escalated,
        escalation_reason=escalation_reason,
        verifier_confusion=VerifierConfusionCounts(),
        config_hash=cfg_hash,
    )


def _worker_call(kwargs: dict[str, object]) -> EpisodeResult:
    return run_single_episode(**kwargs)  # type: ignore[arg-type]


def run_sweep(
    seeds: list[int],
    system_id: SystemId = "B5",
    fault_config: FaultInjectionConfig | None = None,
    proposer_kind: ProposerKind = "heuristic",
    fault_type: FaultType | None = None,
    mismatch_scale: float = 1.0,
    robust_k: int = 1,
    operator_delay_s: float = 60.0,
    horizon_s: float = 600.0,
    n_workers: int = 1,
    config_hash: str | None = None,
) -> list[EpisodeResult]:
    """Run episodes over seeds in serial (n_workers=1) or parallel, preserving exact seed order."""
    tasks = [
        {
            "seed": seed,
            "system_id": system_id,
            "fault_config": fault_config,
            "proposer_kind": proposer_kind,
            "fault_type": fault_type,
            "mismatch_scale": mismatch_scale,
            "robust_k": robust_k,
            "operator_delay_s": operator_delay_s,
            "horizon_s": horizon_s,
            "config_hash": config_hash,
        }
        for seed in seeds
    ]
    if n_workers <= 1:
        return [_worker_call(t) for t in tasks]
    with ProcessPoolExecutor(max_workers=n_workers) as executor:
        return list(executor.map(_worker_call, tasks))


def save_results_parquet(results: list[EpisodeResult], path: str | Path) -> None:
    """Persist a list of EpisodeResult models to a Parquet file."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, object]] = []
    for res in results:
        row = res.model_dump(mode="json")
        conf = row.pop("verifier_confusion")
        row["tp"] = conf["true_positives"]
        row["fp"] = conf["false_positives"]
        row["tn"] = conf["true_negatives"]
        row["fn"] = conf["false_negatives"]
        rows.append(row)
    table = pa.Table.from_pylist(rows)
    pq.write_table(table, out_path)


def load_results_parquet(path: str | Path) -> list[EpisodeResult]:
    """Load EpisodeResult models back from a Parquet file produced by save_results_parquet()."""
    table = pq.read_table(path)
    results: list[EpisodeResult] = []
    for row in table.to_pylist():
        conf = VerifierConfusionCounts(
            true_positives=int(row.pop("tp", 0)),
            false_positives=int(row.pop("fp", 0)),
            true_negatives=int(row.pop("tn", 0)),
            false_negatives=int(row.pop("fn", 0)),
        )
        row["verifier_confusion"] = conf
        results.append(EpisodeResult.model_validate(row))
    return results
