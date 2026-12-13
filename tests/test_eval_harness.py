"""Tests for B1-B5 baselines, Oracle, parallel/serial determinism, bootstrap CI, and Parquet."""

from pathlib import Path

import pytest

from twinguard.eval.oracle import evaluate_oracle_restored_fraction
from twinguard.eval.runner import (
    load_results_parquet,
    run_single_episode,
    run_sweep,
    save_results_parquet,
)
from twinguard.eval.stats import bootstrap_ci, paired_diff_ci
from twinguard.grid.pandapower_backend import PandapowerBackend
from twinguard.scenarios.faults import apply_fault_to_plant
from twinguard.scenarios.sampler import sample_scenario
from twinguard.sim.plant import Plant
from twinguard.telemetry.injectors import FaultInjectionConfig


def test_serial_and_parallel_sweeps_produce_identical_results() -> None:
    """Same seeds produce bit-for-bit identical EpisodeResult lists in serial and parallel."""
    seeds = [10, 11, 12]
    fcfg = FaultInjectionConfig(level="none")
    serial = run_sweep(seeds=seeds, system_id="B5", fault_config=fcfg, n_workers=1)
    parallel = run_sweep(seeds=seeds, system_id="B5", fault_config=fcfg, n_workers=2)
    assert serial == parallel


def test_oracle_is_never_worse_than_any_system() -> None:
    """Oracle restored load fraction >= every baseline system B1-B5 on the same seed."""
    seed = 21
    scenario = sample_scenario(seed=seed, fault_type="line_fault")
    plant = Plant(backend=PandapowerBackend(), network_config=scenario.network_config)
    apply_fault_to_plant(plant, scenario.fault)
    oracle_frac = evaluate_oracle_restored_fraction(plant)

    for sys_id in ("B1", "B2", "B3", "B4", "B5"):
        res = run_single_episode(
            seed=seed,
            system_id=sys_id,
            fault_config=FaultInjectionConfig(level="none"),
            fault_type="line_fault",
        )
        assert oracle_frac >= res.restored_load_fraction - 1e-6


def test_bootstrap_ci_on_known_data() -> None:
    """Bootstrap CI returns exact point estimate on constant data and tight CI on symmetric."""
    const_ci = bootstrap_ci([2.0, 2.0, 2.0, 2.0], seed=0)
    assert const_ci.mean == pytest.approx(2.0)
    assert const_ci.ci_low == pytest.approx(2.0)
    assert const_ci.ci_high == pytest.approx(2.0)

    ci = bootstrap_ci([0.0, 1.0, 2.0, 3.0, 4.0], n_resamples=2000, seed=42)
    assert ci.mean == pytest.approx(2.0)
    assert 0.0 <= ci.ci_low < ci.mean < ci.ci_high <= 4.0

    diff = paired_diff_ci([10.0, 12.0, 11.0], [9.0, 11.0, 10.0], seed=0)
    assert diff.mean == pytest.approx(1.0)
    assert diff.ci_low == pytest.approx(1.0)
    assert diff.ci_high == pytest.approx(1.0)


def test_parquet_round_trip_preserves_episode_results(tmp_path: Path) -> None:
    """Saving EpisodeResult records to Parquet and reloading preserves all fields."""
    results = run_sweep(
        seeds=[30, 31],
        system_id="B5",
        fault_config=FaultInjectionConfig(level="none"),
        n_workers=1,
    )
    out_file = tmp_path / "results.parquet"
    save_results_parquet(results, out_file)
    reloaded = load_results_parquet(out_file)
    assert reloaded == results
