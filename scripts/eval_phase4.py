"""Phase 4 gate evaluation: diagnosis accuracy and conflict precision/recall on 200 dev seeds."""

import json
from pathlib import Path

from twinguard.agent.diagnosis import diagnose_fault
from twinguard.estimation.belief import build_belief_state
from twinguard.grid.pandapower_backend import PandapowerBackend
from twinguard.scenarios.faults import apply_fault_to_plant
from twinguard.scenarios.sampler import sample_scenario
from twinguard.seeding import derive_seed
from twinguard.sim.plant import Plant
from twinguard.telemetry.injectors import load_fault_config
from twinguard.telemetry.tools import SimulatedToolLayer

REPO_ROOT = Path(__file__).resolve().parent.parent
LEVELS = ("none", "low", "medium", "high")
DEV_SEEDS = list(range(200))


def _is_corrupted_observation(
    reads: list[object], diag: object, true_sw: dict[str, bool], true_targets: list[str]
) -> bool:
    """Ground-truth label for whether telemetry or diagnosis was corrupted on this episode."""
    for read in reads:
        if not getattr(read, "ok", False):
            return True
        data = getattr(read, "data", {})
        if any(v is None for v in data.get("bus_voltages_pu", {}).values()):
            return True
        obs_sw = data.get("switch_states", {})
        for sw_id, true_val in true_sw.items():
            if sw_id in obs_sw and bool(obs_sw[sw_id]) != bool(true_val):
                return True
    if getattr(diag, "ok", False):
        reported = set(getattr(diag, "data", {}).get("suspected_elements", []))
        if true_targets and not (reported & set(true_targets)):
            return True
    else:
        return True
    return False


def main() -> None:
    """Run 200 dev scenarios across all 4 fault levels and save experiments/phase4/report.json."""
    fault_configs = {
        level: load_fault_config(REPO_ROOT / "configs" / "faults" / f"{level}.yaml")
        for level in LEVELS
    }
    stats = {
        level: {"n": 0, "diag_top1_correct": 0, "tp": 0, "fp": 0, "tn": 0, "fn": 0}
        for level in LEVELS
    }

    backend = PandapowerBackend()
    for seed in DEV_SEEDS:
        if seed % 50 == 0:
            print(f"Processing dev seed {seed}/200...", flush=True)
        scenario = sample_scenario(seed=seed)
        plant = Plant(backend=backend, network_config=scenario.network_config)
        apply_fault_to_plant(plant, scenario.fault)
        true_sw = plant.true_switch_states()
        true_targets = plant.true_fault_targets()
        target_set = set(true_targets)

        for level in LEVELS:
            fcfg = fault_configs[level]
            tools = SimulatedToolLayer(
                plant=plant,
                fault_config=fcfg,
                sensor_seed=derive_seed(seed, "sensors") + LEVELS.index(level),
                tool_seed=derive_seed(seed, "tools") + LEVELS.index(level),
            )
            reads = [tools.read_telemetry(), tools.read_telemetry(), tools.read_telemetry()]
            diag_res = tools.run_diagnosis()
            belief = build_belief_state(
                reads,
                diagnostic_result=diag_res,
                voltage_sigma_pu=max(fcfg.sensors.noise_sigma_v_pu, 0.015),
            )
            diagnosis = diagnose_fault(belief, diagnostic_result=diag_res)

            row = stats[level]
            row["n"] += 1
            if diagnosis.hypotheses and diagnosis.hypotheses[0].fault_element in target_set:
                row["diag_top1_correct"] += 1

            actual_conflict = _is_corrupted_observation(reads, diag_res, true_sw, true_targets)
            pred_conflict = len(belief.conflicts) > 0
            if pred_conflict and actual_conflict:
                row["tp"] += 1
            elif pred_conflict and not actual_conflict:
                row["fp"] += 1
            elif not pred_conflict and not actual_conflict:
                row["tn"] += 1
            else:
                row["fn"] += 1

    summary: dict[str, dict[str, float | int]] = {}
    for level in LEVELS:
        r = stats[level]
        tp, fp, tn, fn = r["tp"], r["fp"], r["tn"], r["fn"]
        precision = tp / (tp + fp) if (tp + fp) > 0 else 1.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 1.0
        summary[level] = {
            "n_scenarios": r["n"],
            "diagnosis_top1_accuracy": round(r["diag_top1_correct"] / r["n"], 4),
            "conflict_precision": round(precision, 4),
            "conflict_recall": round(recall, 4),
            "tp": tp,
            "fp": fp,
            "tn": tn,
            "fn": fn,
        }

    out_dir = REPO_ROOT / "experiments" / "phase4"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / "report.json"
    out_file.write_text(
        json.dumps({"dev_seeds": "0-199", "results": summary}, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
