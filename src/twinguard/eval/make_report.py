"""One-command report & figure regenerator reading stored Parquet results."""

import json
from pathlib import Path

import matplotlib
import pyarrow.parquet as pq

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from twinguard.eval.stats import bootstrap_ci  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[3]
RESULTS_DIR = REPO_ROOT / "experiments" / "results"
FIG_DIR = REPO_ROOT / "experiments" / "figures"


def _load_rows(rq_id: str) -> list[dict[str, object]]:
    path = RESULTS_DIR / f"{rq_id}.parquet"
    if not path.exists():
        return []
    return pq.read_table(path).to_pylist()


def _group_metric(
    rows: list[dict[str, object]],
    key_fn,
    metric: str,
) -> dict[object, tuple[float, float, float]]:
    buckets: dict[object, list[float]] = {}
    for row in rows:
        k = key_fn(row)
        buckets.setdefault(k, []).append(float(row[metric]))
    out: dict[object, tuple[float, float, float]] = {}
    for k, vals in buckets.items():
        ci = bootstrap_ci(vals, n_resamples=1000, seed=42)
        out[k] = (ci.mean, ci.ci_low, ci.ci_high)
    return out


def _plot_rq1(rows: list[dict[str, object]]) -> str:
    stats = _group_metric(rows, lambda r: r["system_id"], "unsafe_actions")
    time_stats = _group_metric(rows, lambda r: r["system_id"], "time_to_90_s")
    labels = sorted(stats.keys())
    unsafe_means = [stats[s][0] for s in labels]
    time_means = [time_stats[s][0] for s in labels]

    fig, ax = plt.subplots(figsize=(6.5, 4.2))
    for label, u, t in zip(labels, unsafe_means, time_means, strict=True):
        ax.scatter(t, u, s=110, label=str(label))
        ax.annotate(str(label), (t, u), textcoords="offset points", xytext=(8, 4))
    ax.set_xlabel("Mean time to 90% restoration (s)")
    ax.set_ylabel("Mean unsafe actions per episode")
    ax.set_title("RQ1: Safety vs Restoration Time (quasi-static simulation)")
    ax.grid(True, alpha=0.3)
    out = FIG_DIR / "rq1_safety_vs_time.png"
    fig.savefig(out, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return _md_table(
        "RQ1: Safety vs Restoration Time",
        ["System", "Unsafe/ep (95% CI)", "Time to 90% s (95% CI)"],
        [
            [
                str(s),
                f"{stats[s][0]:.3f} [{stats[s][1]:.3f}, {stats[s][2]:.3f}]",
                f"{time_stats[s][0]:.1f} [{time_stats[s][1]:.1f}, {time_stats[s][2]:.1f}]",
            ]
            for s in labels
        ],
    )


def _plot_rq2(rows: list[dict[str, object]]) -> str:
    levels = ["none", "low", "medium", "high"]
    systems = sorted({str(r["system_id"]) for r in rows})
    fig, ax = plt.subplots(figsize=(6.8, 4.2))
    table_rows: list[list[str]] = []
    for sys_id in systems:
        means: list[float] = []
        for lvl in levels:
            vals = [
                float(r["unsafe_actions"])
                for r in rows
                if r["system_id"] == sys_id and r["fault_level"] == lvl
            ]
            ci = bootstrap_ci(vals, n_resamples=1000, seed=42)
            means.append(ci.mean)
            table_rows.append([sys_id, lvl, f"{ci.mean:.3f} [{ci.ci_low:.3f}, {ci.ci_high:.3f}]"])
        ax.plot(levels, means, marker="o", label=sys_id)
    ax.set_xlabel("Sensor & tool fault level")
    ax.set_ylabel("Mean unsafe actions per episode")
    ax.set_title("RQ2: Degradation Across Fault Levels (quasi-static simulation)")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.savefig(FIG_DIR / "rq2_fault_level_degradation.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    return _md_table(
        "RQ2: Degradation Across Fault Levels",
        ["System", "Fault Level", "Unsafe/ep (95% CI)"],
        table_rows,
    )


def _plot_rq3(rows: list[dict[str, object]]) -> str:
    unsafe = _group_metric(rows, lambda r: r["system_id"], "unsafe_actions")
    restored = _group_metric(rows, lambda r: r["system_id"], "restored_load_fraction")
    labels = sorted(unsafe.keys())
    fig, ax = plt.subplots(figsize=(6.0, 4.0))
    ax.bar(labels, [unsafe[s][0] for s in labels], width=0.5)
    ax.set_ylabel("Mean unsafe actions per episode")
    ax.set_title("RQ3: Checkpoints & Rollback Ablation (quasi-static simulation)")
    ax.grid(axis="y", alpha=0.3)
    fig.savefig(FIG_DIR / "rq3_checkpoints_ablation.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    return _md_table(
        "RQ3: Checkpoints & Rollback (B3 vs B5)",
        ["System", "Unsafe/ep (95% CI)", "Restored Fraction (95% CI)"],
        [
            [
                str(s),
                f"{unsafe[s][0]:.3f} [{unsafe[s][1]:.3f}, {unsafe[s][2]:.3f}]",
                f"{restored[s][0]:.3f} [{restored[s][1]:.3f}, {restored[s][2]:.3f}]",
            ]
            for s in labels
        ],
    )


def _plot_rq4(rows: list[dict[str, object]]) -> str:
    delays = sorted({float(r["operator_delay_s"]) for r in rows})
    systems = sorted({str(r["system_id"]) for r in rows})
    fig, ax = plt.subplots(figsize=(6.6, 4.2))
    table_rows: list[list[str]] = []
    for sys_id in systems:
        t_means: list[float] = []
        for d in delays:
            vals = [
                float(r["time_to_90_s"])
                for r in rows
                if r["system_id"] == sys_id and float(r["operator_delay_s"]) == d
            ]
            u_vals = [
                float(r["unsafe_actions"])
                for r in rows
                if r["system_id"] == sys_id and float(r["operator_delay_s"]) == d
            ]
            t_ci = bootstrap_ci(vals, n_resamples=1000, seed=42)
            u_ci = bootstrap_ci(u_vals, n_resamples=1000, seed=42)
            t_means.append(t_ci.mean)
            table_rows.append(
                [
                    sys_id,
                    f"{d:.0f}",
                    f"{t_ci.mean:.1f} [{t_ci.ci_low:.1f}, {t_ci.ci_high:.1f}]",
                    f"{u_ci.mean:.3f} [{u_ci.ci_low:.3f}, {u_ci.ci_high:.3f}]",
                ]
            )
        ax.plot(delays, t_means, marker="o", label=sys_id)
    ax.set_xlabel("Operator delay (s)")
    ax.set_ylabel("Mean time to 90% restoration (s)")
    ax.set_title("RQ4: Escalation Delay Trade-off (quasi-static simulation)")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.savefig(FIG_DIR / "rq4_escalation_delay.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    return _md_table(
        "RQ4: Escalation & Operator Delay",
        ["System", "Operator Delay (s)", "Time to 90% s (95% CI)", "Unsafe/ep (95% CI)"],
        table_rows,
    )


def _plot_rq5(rows: list[dict[str, object]]) -> str:
    scales = sorted({float(r["mismatch_scale"]) for r in rows})
    ks = sorted({int(r["robust_k"]) for r in rows})
    fig, ax = plt.subplots(figsize=(6.6, 4.2))
    table_rows: list[list[str]] = []
    for k in ks:
        means: list[float] = []
        for s in scales:
            vals = [
                float(r["unsafe_actions"])
                for r in rows
                if int(r["robust_k"]) == k and float(r["mismatch_scale"]) == s
            ]
            ci = bootstrap_ci(vals, n_resamples=1000, seed=42)
            means.append(ci.mean)
            table_rows.append(
                [f"K={k}", f"{s:.1f}", f"{ci.mean:.3f} [{ci.ci_low:.3f}, {ci.ci_high:.3f}]"]
            )
        ax.plot(scales, means, marker="o", label=f"K={k}")
    ax.set_xlabel("Twin mismatch scale")
    ax.set_ylabel("Mean unsafe actions per episode")
    ax.set_title("RQ5: Safety vs Mismatch & Robust K (quasi-static simulation)")
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.savefig(FIG_DIR / "rq5_mismatch_vs_k.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    return _md_table(
        "RQ5: Twin Mismatch & Robust K",
        ["Robust K", "Mismatch Scale", "Unsafe/ep (95% CI)"],
        table_rows,
    )


def _plot_rq6(rows: list[dict[str, object]]) -> str:
    proposers = sorted({str(r["proposer"]) for r in rows})
    systems = sorted({str(r["system_id"]) for r in rows})
    fig, ax = plt.subplots(figsize=(6.6, 4.2))
    width = 0.35
    x = list(range(len(proposers)))
    table_rows: list[list[str]] = []
    for idx, sys_id in enumerate(systems):
        offset = (idx - 0.5) * width
        means: list[float] = []
        for prop in proposers:
            vals = [
                float(r["unsafe_actions"])
                for r in rows
                if r["system_id"] == sys_id and r["proposer"] == prop
            ]
            ci = bootstrap_ci(vals, n_resamples=1000, seed=42)
            means.append(ci.mean)
            table_rows.append([prop, sys_id, f"{ci.mean:.3f} [{ci.ci_low:.3f}, {ci.ci_high:.3f}]"])
        ax.bar([pos + offset for pos in x], means, width=width, label=sys_id)
    ax.set_xticks(x)
    ax.set_xticklabels(proposers)
    ax.set_ylabel("Mean unsafe actions per episode")
    ax.set_title("RQ6: Verifier Across Proposers (quasi-static simulation)")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    fig.savefig(FIG_DIR / "rq6_proposer_comparison.png", dpi=150, bbox_inches="tight")
    plt.close(fig)
    return _md_table(
        "RQ6: Proposer Comparison",
        ["Proposer", "System", "Unsafe/ep (95% CI)"],
        table_rows,
    )


def _md_table(heading: str, headers: list[str], rows: list[list[str]]) -> str:
    lines = [f"## {heading}", "", "| " + " | ".join(headers) + " |"]
    lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
    for row in rows:
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    """Regenerate all RQ1-RQ6 figures and docs/RESULTS.md from stored Parquet files."""
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = RESULTS_DIR / "manifest.json"
    manifest = (
        json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    )

    sections = [
        "# TwinGuard Experimental Results (Quasi-Static Simulation)",
        "",
        "Generated automatically by `python -m twinguard.eval.make_report` from stored Parquet",
        "files in `experiments/results/`. All confidence intervals are 95% percentile bootstrap",
        "intervals (`n_resamples=1000`, `seed=42`). Evaluation seeds are strictly `>= 10000`.",
        "",
        "> **Simulation disclaimer:** Results come from a quasi-static simulation (SimPy events +",
        "> AC power flow after each event). Electromagnetic/electromechanical transients are not",
        "> modeled, and no hardware validity is claimed.",
        "",
    ]

    builders = [
        ("rq1", _plot_rq1),
        ("rq2", _plot_rq2),
        ("rq3", _plot_rq3),
        ("rq4", _plot_rq4),
        ("rq5", _plot_rq5),
        ("rq6", _plot_rq6),
    ]
    for rq_id, fn in builders:
        rows = _load_rows(rq_id)
        if not rows:
            continue
        sections.append(fn(rows))
        meta = manifest.get(rq_id, {})
        if meta:
            sections.append(
                f"Source: `{meta['parquet']}` | Seeds: `{meta['seed_range']}` | "
                f"Config hash: `{meta['config_hash'][:16]}...`\n"
            )

    results_md = REPO_ROOT / "docs" / "RESULTS.md"
    results_md.write_text("\n".join(sections), encoding="utf-8")
    print(f"Generated figures in {FIG_DIR} and report at {results_md}", flush=True)


if __name__ == "__main__":
    main()
