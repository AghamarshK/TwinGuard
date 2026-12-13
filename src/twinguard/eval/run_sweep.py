"""CLI to execute a TwinGuard RQ experiment YAML and store Parquet results with config hash."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import yaml

from twinguard.config import compute_config_hash
from twinguard.eval.runner import run_single_episode
from twinguard.telemetry.injectors import load_fault_config

REPO_ROOT = Path(__file__).resolve().parents[3]


def _save_labeled_parquet(rows: list[dict[str, object]], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(rows), out_path)


def _execute_task(task: dict[str, object]) -> dict[str, object]:
    res = run_single_episode(
        seed=int(task["seed"]),
        system_id=task["system_id"],  # type: ignore[arg-type]
        fault_config=task["fault_config"],  # type: ignore[arg-type]
        proposer_kind=task["proposer"],  # type: ignore[arg-type]
        mismatch_scale=float(task["mismatch_scale"]),
        robust_k=int(task["robust_k"]),
        operator_delay_s=float(task["operator_delay_s"]),
        horizon_s=float(task["horizon_s"]),
        config_hash=str(task["config_hash"]),
    )
    row = res.model_dump(mode="json")
    row.pop("verifier_confusion")
    row["fault_level"] = task["fault_level"]
    row["proposer"] = task["proposer"]
    row["mismatch_scale"] = float(task["mismatch_scale"])
    row["robust_k"] = int(task["robust_k"])
    row["operator_delay_s"] = float(task["operator_delay_s"])
    return row


def run_experiment_config(config_path: Path, n_workers: int = 1) -> Path:
    """Execute one RQ YAML config using a single shared worker pool and save Parquet results."""
    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    rq_id = str(cfg["rq_id"])
    cfg_hash = compute_config_hash(cfg)
    seeds = [int(cfg["seed_start"]) + i for i in range(int(cfg["n_seeds"]))]
    proposers = list(cfg.get("proposers", [cfg.get("proposer", "noisy")]))
    horizon_s = float(cfg.get("horizon_s", 600.0))

    tasks: list[dict[str, object]] = []
    for fault_level in cfg["fault_levels"]:
        fcfg = load_fault_config(REPO_ROOT / "configs" / "faults" / f"{fault_level}.yaml")
        for proposer_kind in proposers:
            for mismatch_scale in cfg["mismatch_scales"]:
                for robust_k in cfg["robust_ks"]:
                    for op_delay in cfg["operator_delays_s"]:
                        for sys_id in cfg["systems"]:
                            for seed in seeds:
                                tasks.append(
                                    {
                                        "seed": seed,
                                        "system_id": sys_id,
                                        "fault_level": fault_level,
                                        "fault_config": fcfg,
                                        "proposer": proposer_kind,
                                        "mismatch_scale": float(mismatch_scale),
                                        "robust_k": int(robust_k),
                                        "operator_delay_s": float(op_delay),
                                        "horizon_s": horizon_s,
                                        "config_hash": cfg_hash,
                                    }
                                )

    if n_workers <= 1:
        all_rows = [_execute_task(t) for t in tasks]
    else:
        with ProcessPoolExecutor(max_workers=n_workers) as executor:
            all_rows = list(executor.map(_execute_task, tasks, chunksize=4))

    results_dir = REPO_ROOT / "experiments" / "results"
    out_file = results_dir / f"{rq_id}.parquet"
    _save_labeled_parquet(all_rows, out_file)

    manifest_path = results_dir / "manifest.json"
    manifest: dict[str, object] = {}
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest[rq_id] = {
        "config_path": str(config_path.relative_to(REPO_ROOT)).replace("\\", "/"),
        "config_hash": cfg_hash,
        "seed_range": f"{seeds[0]}-{seeds[-1]}",
        "n_rows": len(all_rows),
        "parquet": str(out_file.relative_to(REPO_ROOT)).replace("\\", "/"),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return out_file


def main() -> None:
    """Parse CLI args and run the requested experiment YAML."""
    parser = argparse.ArgumentParser(description="Run a TwinGuard experiment sweep.")
    parser.add_argument("--config", required=True, help="Path to experiment YAML file.")
    parser.add_argument("--workers", type=int, default=8, help="Worker processes (default: 8).")
    args = parser.parse_args()
    out_file = run_experiment_config(Path(args.config).resolve(), n_workers=args.workers)
    print(f"Saved sweep results to {out_file}", flush=True)


if __name__ == "__main__":
    main()
