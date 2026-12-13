"""Deterministic scenario sampler producing reproducible fault episodes."""

import random

from pydantic import BaseModel, ConfigDict

from twinguard.grid.backend import NetworkConfig
from twinguard.scenarios.faults import ALL_FAULT_TYPES, FaultSpec, FaultType
from twinguard.scenarios.traces import TracePoint, generate_trace_point
from twinguard.seeding import derive_seed

LINE_FAULT_CANDIDATES: tuple[str, ...] = ("sw_line_5", "sw_line_10", "sw_line_28")
BREAKER_FAILURE_CANDIDATES: tuple[str, ...] = ("sw_line_5", "sw_line_10", "sw_line_28")
PV_TRIP_CANDIDATES: tuple[str, ...] = ("pv_1", "pv_2", "pv_3")


class Scenario(BaseModel):
    """Complete seeded description of one microgrid fault-response episode."""

    model_config = ConfigDict(extra="forbid")

    scenario_id: str
    seed: int
    network_config: NetworkConfig
    trace: TracePoint
    fault: FaultSpec


def _choose_target(fault_type: FaultType, rng: random.Random) -> str:
    if fault_type == "line_fault":
        return rng.choice(LINE_FAULT_CANDIDATES)
    if fault_type == "breaker_failure":
        return rng.choice(BREAKER_FAILURE_CANDIDATES)
    if fault_type == "pv_trip":
        return rng.choice(PV_TRIP_CANDIDATES)
    if fault_type == "battery_derate":
        return "bess_1"
    if fault_type == "grid_loss":
        return "sw_main"
    raise ValueError(f"Unsupported fault_type: {fault_type!r}")


def sample_scenario(seed: int, fault_type: FaultType | None = None) -> Scenario:
    """Sample a reproducible Scenario from one integer seed (optionally fixing fault_type)."""
    trace_seed = derive_seed(seed, "traces")
    rng = random.Random(trace_seed)

    hour = rng.uniform(7.0, 17.5)
    trace = generate_trace_point(hour_of_day=hour, seed=trace_seed)
    chosen_type = fault_type if fault_type is not None else rng.choice(ALL_FAULT_TYPES)
    target_id = _choose_target(chosen_type, rng)
    severity = round(rng.uniform(0.3, 1.0), 3)

    net_cfg = NetworkConfig(
        network_kind="ieee33_der",
        pv_scale=trace.pv_scale,
        load_scale=trace.load_scale,
        battery_soc_init=0.65,
        gfm_rating_mva=2.0,
        protection_current_pu=1.5,
        require_radial=True,
    )
    fault = FaultSpec(
        fault_type=chosen_type,
        target_id=target_id,
        severity=severity,
        trigger_time_s=10.0,
    )
    return Scenario(
        scenario_id=f"scen_{chosen_type}_{target_id}_s{seed}",
        seed=seed,
        network_config=net_cfg,
        trace=trace,
        fault=fault,
    )


def sample_scenarios(seeds: list[int], fault_type: FaultType | None = None) -> list[Scenario]:
    """Sample a list of reproducible scenarios across the given seeds."""
    return [sample_scenario(seed, fault_type=fault_type) for seed in seeds]
