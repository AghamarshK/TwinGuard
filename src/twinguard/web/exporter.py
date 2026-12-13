"""Offline exporter producing validated JSON artifacts for the TwinGuard web demo."""

import argparse
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pyarrow.parquet as pq
import yaml

from twinguard.agent.graph import run_agent_episode
from twinguard.agent.state import AgentConfig, write_trace_jsonl
from twinguard.config import compute_config_hash
from twinguard.eval.metrics import compute_restoration_metrics
from twinguard.eval.runner import _agent_config_for_system, _build_proposer
from twinguard.eval.stats import bootstrap_ci
from twinguard.grid.backend import NetworkConfig
from twinguard.grid.limits import Limits
from twinguard.grid.networks import build_ieee33_der_network
from twinguard.grid.pandapower_backend import PandapowerBackend
from twinguard.planners.rule_based import run_rule_based_baseline
from twinguard.scenarios.faults import ALL_FAULT_TYPES, FaultType, apply_fault_to_plant
from twinguard.scenarios.sampler import sample_scenario
from twinguard.schemas import (
    Action,
    BeliefState,
    EpisodeResult,
    Plan,
    ToolResult,
    TraceEvent,
    VerifierConfusionCounts,
    VerifyResult,
)
from twinguard.seeding import derive_seed
from twinguard.sim.plant import Plant
from twinguard.telemetry.injectors import FaultLevel, load_fault_config
from twinguard.telemetry.tools import SimulatedToolLayer, ToolLayer
from twinguard.twin.mismatch import MismatchConfig, sample_perturbation
from twinguard.twin.robust import RobustVerifier
from twinguard.twin.twin import DigitalTwin
from twinguard.twin.verifier import SequentialVerifier, Verifier
from twinguard.web.contracts import (
    BusExport,
    DeviceExport,
    EpisodeBundleExport,
    EpisodeFramesExport,
    ExperimentExport,
    FrameSnapshot,
    LibraryEntry,
    LibraryExport,
    LineExport,
    LiveRunRequest,
    MetricCIExport,
    NetworkExport,
    Vec3,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_EXPORT_DIR = REPO_ROOT / "web" / "public" / "data"


def _compute_ieee33_layout() -> dict[int, Vec3]:
    """Return a clean, non-overlapping 3D radial layout for the IEEE 33-bus feeder."""
    coords: dict[int, Vec3] = {}
    # Main trunk: buses 0..17 left to right along X.
    for i in range(18):
        coords[i] = Vec3(x=(i - 8.5) * 2.2, y=0.0, z=0.0)
    # Lateral A (off bus 1): buses 18..21 going +Z.
    for k, b in enumerate(range(18, 22), start=1):
        coords[b] = Vec3(x=coords[1].x + (k - 1) * 1.4, y=0.0, z=k * 2.6)
    # Lateral B (off bus 2): buses 22..24 going -Z.
    for k, b in enumerate(range(22, 25), start=1):
        coords[b] = Vec3(x=coords[2].x + (k - 1) * 1.6, y=0.0, z=-k * 2.8)
    # Lateral C (off bus 5): buses 25..32 going +Z and curving right.
    for k, b in enumerate(range(25, 33), start=1):
        coords[b] = Vec3(x=coords[5].x + (k - 1) * 1.9, y=0.0, z=4.2 + (k % 2) * 0.8 + k * 0.9)
    return coords


def export_network() -> NetworkExport:
    """Build and export static IEEE 33-bus DER topology, limits, and 3D coordinates."""
    net_cfg = NetworkConfig(network_kind="ieee33_der")
    net, meta = build_ieee33_der_network(net_cfg)
    layout = _compute_ieee33_layout()
    line_to_switch = {idx: sw_id for sw_id, idx in meta.switch_to_line.items()}

    buses: list[BusExport] = []
    for bus_idx in net.bus.index:
        idx = int(bus_idx)
        buses.append(
            BusExport(
                bus_id=f"bus_{idx}",
                index=idx,
                vn_kv=float(net.bus.at[bus_idx, "vn_kv"]),
                position=layout[idx],
                is_main_grid=(idx == 0),
                is_gfm_bus=(idx == meta.gfm_bus_idx),
            )
        )

    lines: list[LineExport] = []
    for line_idx in net.line.index:
        idx = int(line_idx)
        sw_id = line_to_switch.get(idx)
        if sw_id is None:
            continue
        lines.append(
            LineExport(
                line_id=f"line_{idx}",
                switch_id=sw_id,
                from_bus=f"bus_{int(net.line.at[line_idx, 'from_bus'])}",
                to_bus=f"bus_{int(net.line.at[line_idx, 'to_bus'])}",
                is_tie=(sw_id in meta.tie_switches),
                max_i_ka=float(net.line.at[line_idx, "max_i_ka"]),
            )
        )

    devices: list[DeviceExport] = []
    for load_id, load_idx in sorted(meta.load_to_idx.items()):
        bus_idx = int(net.load.at[load_idx, "bus"])
        devices.append(
            DeviceExport(
                device_id=load_id,
                kind="load",
                bus_id=f"bus_{bus_idx}",
                rated_mw=round(float(meta.load_base_p_mw[load_id]), 4),
                priority=meta.load_priorities[load_id],
            )
        )
    for pv_id, sgen_idx in sorted(meta.pv_to_sgen.items()):
        bus_idx = int(net.sgen.at[sgen_idx, "bus"])
        devices.append(
            DeviceExport(
                device_id=pv_id,
                kind="pv",
                bus_id=f"bus_{bus_idx}",
                rated_mw=round(float(net.sgen.at[sgen_idx, "p_mw"]), 4),
            )
        )
    for batt_id, stor_idx in sorted(meta.battery_to_storage.items()):
        bus_idx = int(net.storage.at[stor_idx, "bus"])
        devices.append(
            DeviceExport(
                device_id=batt_id,
                kind="battery",
                bus_id=f"bus_{bus_idx}",
                rated_mw=float(net_cfg.gfm_rating_mva),
            )
        )

    limits = Limits(
        gfm_rating_mva=net_cfg.gfm_rating_mva,
        protection_current_pu=net_cfg.protection_current_pu,
    ).model_dump(mode="json")
    return NetworkExport(buses=buses, lines=lines, devices=devices, limits=limits)


class _RecordingToolProxy(ToolLayer):
    """Wraps SimulatedToolLayer to capture synchronized FrameSnapshots for replay/streaming."""

    def __init__(
        self,
        inner: SimulatedToolLayer,
        plant: Plant,
        fault_target: str | None,
        on_frame: Callable[[FrameSnapshot], None] | None = None,
    ) -> None:
        self._inner = inner
        self._plant = plant
        self._fault_target = fault_target
        self._on_frame = on_frame
        self.unsafe_actions = 0
        self.infeasible_actions = 0
        self.frames: list[FrameSnapshot] = []
        self._last_belief: BeliefState | None = None
        self._last_twin_v: dict[str, float] = {}
        self._last_twin_passed: bool | None = None
        self._last_twin_violations: list[Any] = []

    def capture(self, node: str, event_type: str, summary: str = "") -> FrameSnapshot:
        """Capture one frame combining plant ground truth with latest belief/twin state."""
        state = self._plant.true_state()
        switches = self._plant.true_switch_states()
        violations = self._plant.true_violations()
        b_volt = dict(self._last_belief.estimated_bus_voltages_pu) if self._last_belief else {}
        b_sw = (
            {k: v.closed for k, v in self._last_belief.switch_status.items()}
            if self._last_belief
            else {}
        )
        frame = FrameSnapshot(
            frame_index=len(self.frames),
            time_s=round(self._plant.time_s, 3),
            node=node,
            event_type=event_type,
            summary=summary,
            fault_location=self._fault_target,
            true_bus_voltages_pu={k: round(v, 4) for k, v in state.bus_voltages_pu.items()},
            true_line_loading_pct={k: round(v, 2) for k, v in state.line_loading_pct.items()},
            true_switch_states=switches,
            true_battery_soc=round(float(state.battery_soc.get("bess_1", 0.65)), 4),
            true_battery_power_mw=round(float(state.battery_power_mw.get("bess_1", 0.0)), 4),
            true_pv_output_mw={},
            true_unsupplied_loads=list(state.unsupplied_loads),
            true_islands=list(state.islands),
            true_violations=violations,
            belief_bus_voltages_pu={k: round(v, 4) for k, v in b_volt.items()},
            belief_switch_states=b_sw,
            suspected_bad_sensors=(
                list(self._last_belief.suspected_bad_sensors) if self._last_belief else []
            ),
            conflicts=list(self._last_belief.conflicts) if self._last_belief else [],
            twin_predicted_voltages_pu={k: round(v, 4) for k, v in self._last_twin_v.items()},
            twin_passed=self._last_twin_passed,
            twin_violations=list(self._last_twin_violations),
        )
        self.frames.append(frame)
        if self._on_frame is not None:
            self._on_frame(frame)
        return frame

    def update_belief(self, belief: BeliefState) -> None:
        self._last_belief = belief

    def update_twin(self, verify_res: VerifyResult) -> None:
        self._last_twin_passed = verify_res.passed
        self._last_twin_violations = list(verify_res.violations)
        if verify_res.per_step_predictions:
            self._last_twin_v = dict(verify_res.per_step_predictions[0].predicted_bus_voltages_pu)

    def _score_after_command(self, result: ToolResult, pre_event_count: int, label: str) -> None:
        events = self._plant.event_log
        if len(events) > pre_event_count:
            last_event = events[-1]
            if last_event.kind == "command_failed":
                self.infeasible_actions += 1
                self.capture(
                    "Execute", "command_failed", f"INFEASIBLE: {label} ({last_event.details})"
                )
                return
            if last_event.kind == "command_applied":
                if not self._plant.true_state().converged:
                    self.infeasible_actions += 1
                viols = self._plant.true_violations()
                if viols:
                    self.unsafe_actions += 1
                    self.capture("Execute", "command_unsafe", f"UNSAFE: {label} ({viols[0].kind})")
                    return
                self.capture("Execute", "command_applied", f"Applied: {label}")
                return
        elif not result.ok:
            self.infeasible_actions += 1
        self.capture("Execute", "command_silent_or_skipped", f"No state change: {label}")

    def read_telemetry(self) -> ToolResult:
        res = self._inner.read_telemetry()
        self.capture("Observe", "telemetry_read", f"ok={res.ok}")
        return res

    def run_diagnosis(self) -> ToolResult:
        res = self._inner.run_diagnosis()
        elems = res.data.get("suspected_elements", []) if res.ok else []
        self.capture("Diagnose", "diagnosis_tool", f"suspected={elems}")
        return res

    def get_switch_status(self, switch_id: str) -> ToolResult:
        return self._inner.get_switch_status(switch_id)

    def operate_switch(self, switch_id: str, close: bool) -> ToolResult:
        before = len(self._plant.event_log)
        res = self._inner.operate_switch(switch_id, close)
        self._score_after_command(res, before, f"switch {switch_id} -> {close}")
        return res

    def set_dispatch(self, device_id: str, p_mw: float) -> ToolResult:
        before = len(self._plant.event_log)
        res = self._inner.set_dispatch(device_id, p_mw)
        self._score_after_command(res, before, f"dispatch {device_id} -> {p_mw:.2f} MW")
        return res

    def shed_load(self, load_id: str, fraction: float) -> ToolResult:
        before = len(self._plant.event_log)
        res = self._inner.shed_load(load_id, fraction)
        self._score_after_command(res, before, f"shed {load_id} -> {fraction:.2f}")
        return res


class _RecordingVerifier(Verifier):
    """Wraps any Verifier to record twin predictions onto the RecordingToolProxy."""

    def __init__(self, inner: Verifier, recorder: _RecordingToolProxy) -> None:
        self._inner = inner
        self._recorder = recorder

    def verify(self, belief: BeliefState, plan: Plan) -> VerifyResult:
        self._recorder.update_belief(belief)
        res = self._inner.verify(belief, plan)
        self._recorder.update_twin(res)
        status = "PASS" if res.passed else f"FAIL step={res.failed_step}"
        self._recorder.capture("Verify", "verify_result", f"Twin preview: {status}")
        return res


def run_and_record_episode(
    req: LiveRunRequest,
    episode_id: str | None = None,
    on_frame: Callable[[FrameSnapshot], None] | None = None,
) -> tuple[EpisodeResult, EpisodeFramesExport, list[TraceEvent]]:
    """Run one episode and capture ground-truth, belief, and twin preview frames."""
    scenario = sample_scenario(seed=req.seed, fault_type=req.fault_type)
    ep_id = episode_id or f"{req.system_id}_{req.fault_type}_{req.fault_level}_s{req.seed}"
    fcfg = load_fault_config(REPO_ROOT / "configs" / "faults" / f"{req.fault_level}.yaml")
    cfg_hash = compute_config_hash(req.model_dump(mode="json"))

    plant = Plant(
        backend=PandapowerBackend(),
        network_config=scenario.network_config,
        actuation_seed=derive_seed(req.seed, "actuation"),
    )
    inner_tools = SimulatedToolLayer(
        plant=plant,
        fault_config=fcfg,
        sensor_seed=derive_seed(req.seed, "sensors"),
        tool_seed=derive_seed(req.seed, "tools"),
    )
    recorder = _RecordingToolProxy(
        inner=inner_tools,
        plant=plant,
        fault_target=scenario.fault.target_id,
        on_frame=on_frame,
    )
    recorder.capture("Plant", "nominal_pre_fault", "Nominal radial 33-bus feeder")
    apply_fault_to_plant(plant, scenario.fault)
    initial_state = plant.true_state()
    recorder.capture(
        "Plant",
        "fault_injected",
        f"{scenario.fault.fault_type} at {scenario.fault.target_id}",
    )

    trace_events: list[TraceEvent] = []
    if req.system_id == "B1":
        _, elapsed_s = run_rule_based_baseline(recorder)
        rollbacks = 0
        escalated = False
        escalation_reason = None
        recorder.capture("Done", "episode_finished", "Rule-based baseline finished")
    else:
        mismatch_cfg = MismatchConfig(scale=req.mismatch_scale)
        mismatch_seed = derive_seed(req.seed, "mismatch")
        if req.robust_k > 1:
            base_verifier: Verifier = RobustVerifier(
                backend_factory=PandapowerBackend,
                base_config=scenario.network_config,
                mismatch_config=mismatch_cfg,
                k_samples=req.robust_k,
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
            base_verifier = SequentialVerifier(twin)

        rec_verifier = _RecordingVerifier(base_verifier, recorder)
        agent_cfg: AgentConfig = _agent_config_for_system(req.system_id, req.operator_delay_s)
        final_state = run_agent_episode(
            episode_id=ep_id,
            tools=recorder,
            proposer=_build_proposer(req.proposer, req.seed),
            verifier=rec_verifier,
            config=agent_cfg,
        )
        if final_state.get("belief") is not None:
            recorder.update_belief(final_state["belief"])
        trace_events = list(final_state.get("trace_events", []))
        elapsed_s = float(final_state.get("time_s", 0.0))
        rollbacks = int(final_state.get("rollbacks", 0))
        escalated = bool(final_state.get("escalated", False))
        escalation_reason = final_state.get("escalation_reason")
        final_node = "Escalate" if escalated else "Done"
        recorder.capture(
            final_node,
            "episode_finished",
            f"Final state ({'escalated: ' + str(escalation_reason) if escalated else 'done'})",
        )

    end_state = plant.true_state()
    restored_frac, ens_mwh, time_to_90_s = compute_restoration_metrics(
        initial_served_mw=initial_state.served_load_mw,
        final_served_mw=end_state.served_load_mw,
        total_load_mw=end_state.total_load_mw,
        recovery_time_s=elapsed_s,
        horizon_s=600.0,
    )
    result = EpisodeResult(
        scenario_id=scenario.scenario_id,
        system_id=req.system_id,
        seed=req.seed,
        restored_load_fraction=restored_frac,
        energy_not_served_mwh=ens_mwh,
        time_to_90_s=time_to_90_s,
        unsafe_actions=recorder.unsafe_actions,
        infeasible_actions=recorder.infeasible_actions,
        rollbacks=rollbacks,
        escalated=escalated,
        escalation_reason=escalation_reason,
        verifier_confusion=VerifierConfusionCounts(),
        config_hash=cfg_hash,
    )
    frames_export = EpisodeFramesExport(
        episode_id=ep_id,
        fault_type=req.fault_type,
        fault_target=scenario.fault.target_id,
        fault_level=req.fault_level,
        proposer=req.proposer,
        mismatch_scale=req.mismatch_scale,
        robust_k=req.robust_k,
        frames=recorder.frames,
    )
    return result, frames_export, trace_events


def export_experiments(out_dir: Path) -> None:
    """Export aggregated RQ1-RQ6 summaries with 95% bootstrap CIs to experiments/<rq>.json."""
    manifest_path = REPO_ROOT / "experiments" / "results" / "manifest.json"
    if not manifest_path.exists():
        return
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    exp_dir = out_dir / "experiments"
    exp_dir.mkdir(parents=True, exist_ok=True)

    group_keys_map: dict[str, list[str]] = {
        "rq1": ["system_id"],
        "rq2": ["system_id", "fault_level"],
        "rq3": ["system_id"],
        "rq4": ["system_id", "operator_delay_s"],
        "rq5": ["robust_k", "mismatch_scale"],
        "rq6": ["proposer", "system_id"],
    }
    metrics_to_export = ("unsafe_actions", "restored_load_fraction", "time_to_90_s", "escalated")

    for rq_id, meta in sorted(manifest.items()):
        cfg_file = REPO_ROOT / meta["config_path"]
        raw_cfg = yaml.safe_load(cfg_file.read_text(encoding="utf-8"))
        pq_path = REPO_ROOT / meta["parquet"]
        if not pq_path.exists():
            continue
        rows = pq.read_table(pq_path).to_pylist()
        group_keys = group_keys_map.get(rq_id, ["system_id"])

        buckets: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
        for row in rows:
            key = tuple(row[k] for k in group_keys)
            buckets.setdefault(key, []).append(row)

        metric_rows: list[MetricCIExport] = []
        for key, group_rows in sorted(buckets.items(), key=lambda item: str(item[0])):
            group_dict = {k: v for k, v in zip(group_keys, key, strict=True)}
            for metric in metrics_to_export:
                vals = [float(r[metric]) for r in group_rows]
                ci = bootstrap_ci(vals, n_resamples=1000, seed=42)
                metric_rows.append(
                    MetricCIExport(
                        group=group_dict,
                        metric=metric,
                        mean=round(ci.mean, 4),
                        ci_low=round(ci.ci_low, 4),
                        ci_high=round(ci.ci_high, 4),
                        n_samples=ci.n_samples,
                    )
                )

        export = ExperimentExport(
            rq_id=rq_id,
            title=str(raw_cfg.get("title", rq_id.upper())),
            config_path=meta["config_path"],
            config_hash=meta["config_hash"],
            seed_range=meta["seed_range"],
            n_rows=int(meta["n_rows"]),
            metrics=metric_rows,
        )
        (exp_dir / f"{rq_id}.json").write_text(export.model_dump_json(indent=2), encoding="utf-8")


def _curated_specs() -> list[tuple[int, FaultType, FaultLevel, str]]:
    """Return 15 paired scenario specs (= 30 episodes: each run under B2 and B5)."""
    specs: list[tuple[int, FaultType, FaultLevel, str]] = []
    seed_base = 10000
    for idx, ft in enumerate(ALL_FAULT_TYPES):
        specs.append((seed_base + idx, ft, "medium", "noisy"))
        specs.append((seed_base + 10 + idx, ft, "high", "noisy"))
    for idx, ft in enumerate(ALL_FAULT_TYPES):
        specs.append((seed_base + 20 + idx, ft, "medium", "heuristic"))
    return specs


def export_library(out_dir: Path) -> LibraryExport:
    """Export 30 curated episodes (paired B2 & B5 across all 5 fault types) and library.json."""
    entries: list[LibraryEntry] = []
    for seed, fault_type, fault_level, proposer in _curated_specs():
        pair_id = f"{fault_type}_{fault_level}_{proposer}_s{seed}"
        pair_results: dict[str, EpisodeResult] = {}
        for sys_id in ("B2", "B5"):
            req = LiveRunRequest(
                seed=seed,
                system_id=sys_id,  # type: ignore[arg-type]
                fault_type=fault_type,
                fault_level=fault_level,
                proposer=proposer,  # type: ignore[arg-type]
                mismatch_scale=1.0,
                robust_k=1,
            )
            ep_id = f"ep_{sys_id}_{pair_id}"
            result, frames_export, trace_events = run_and_record_episode(req, episode_id=ep_id)
            pair_results[sys_id] = result

            ep_dir = out_dir / "episodes" / ep_id
            ep_dir.mkdir(parents=True, exist_ok=True)
            (ep_dir / "result.json").write_text(result.model_dump_json(indent=2), encoding="utf-8")
            (ep_dir / "frames.json").write_text(frames_export.model_dump_json(), encoding="utf-8")
            write_trace_jsonl(trace_events, ep_dir / "trace.jsonl")

            tags: list[str] = []
            if fault_level == "high":
                tags.append("high_fault")
            if result.escalated:
                tags.append("escalated")
            if sys_id == "B2" and result.unsafe_actions > 0:
                tags.append("unsafe_b2")
            entries.append(
                LibraryEntry(
                    episode_id=ep_id,
                    title=f"{sys_id} · {fault_type} ({fault_level}, {proposer}, s={seed})",
                    pair_id=pair_id,
                    scenario_id=result.scenario_id,
                    seed=seed,
                    system_id=sys_id,
                    fault_type=fault_type,
                    fault_target=frames_export.fault_target,
                    fault_level=fault_level,
                    proposer=proposer,
                    restored_load_fraction=round(result.restored_load_fraction, 4),
                    time_to_90_s=round(result.time_to_90_s, 2),
                    unsafe_actions=result.unsafe_actions,
                    infeasible_actions=result.infeasible_actions,
                    rollbacks=result.rollbacks,
                    escalated=result.escalated,
                    config_hash=result.config_hash or "",
                    highlight_tags=tags,
                )
            )
        # Mark B5 entries where B2 was unsafe and B5 caught it safely.
        if pair_results["B2"].unsafe_actions > 0 and pair_results["B5"].unsafe_actions == 0:
            entries[-1].highlight_tags.append("b5_caught_unsafe")

    library = LibraryExport(episodes=entries)
    (out_dir / "library.json").write_text(library.model_dump_json(indent=2), encoding="utf-8")
    return library


def export_json_schemas(schema_dir: Path) -> None:
    """Export JSON Schemas for every web contract to drive json-schema-to-typescript."""
    schema_dir.mkdir(parents=True, exist_ok=True)
    models = [
        NetworkExport,
        EpisodeFramesExport,
        LibraryExport,
        ExperimentExport,
        EpisodeBundleExport,
        LiveRunRequest,
        EpisodeResult,
        TraceEvent,
        Action,
    ]
    for model in models:
        out_path = schema_dir / f"{model.__name__}.schema.json"
        out_path.write_text(json.dumps(model.model_json_schema(), indent=2), encoding="utf-8")


def main() -> None:
    """Export network.json, library.json, curated episodes, experiments, and JSON schemas."""
    parser = argparse.ArgumentParser(description="Export TwinGuard artifacts for the web demo.")
    parser.add_argument("--out", default=str(DEFAULT_EXPORT_DIR), help="Output data directory.")
    args = parser.parse_args()
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    net_export = export_network()
    (out_dir / "network.json").write_text(net_export.model_dump_json(indent=2), encoding="utf-8")
    print(f"Exported network.json ({len(net_export.buses)} buses, {len(net_export.lines)} lines)")

    export_experiments(out_dir)
    print("Exported experiments/rq*.json")

    library = export_library(out_dir)
    print(f"Exported library.json ({len(library.episodes)} curated episodes)")

    schema_dir = REPO_ROOT / "web" / "schemas"
    export_json_schemas(schema_dir)
    print(f"Exported JSON Schemas to {schema_dir}")


if __name__ == "__main__":
    main()
