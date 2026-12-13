"""Pydantic v2 contracts shared between the exporter, FastAPI API, and TypeScript UI."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from twinguard.schemas import Conflict, EpisodeResult, Violation


class Vec3(BaseModel):
    """3D coordinate (meters/layout units) for a bus node in the Three.js scene."""

    model_config = ConfigDict(extra="forbid")

    x: float
    y: float = 0.0
    z: float


class BusExport(BaseModel):
    """Static metadata and 3D layout coordinate for a single bus."""

    model_config = ConfigDict(extra="forbid")

    bus_id: str
    index: int
    vn_kv: float
    position: Vec3
    is_main_grid: bool = False
    is_gfm_bus: bool = False


class LineExport(BaseModel):
    """Static topology record for a line segment and its associated switch."""

    model_config = ConfigDict(extra="forbid")

    line_id: str
    switch_id: str | None = None
    from_bus: str
    to_bus: str
    is_tie: bool = False
    max_i_ka: float


class DeviceExport(BaseModel):
    """Static metadata for a load, PV plant, or battery storage unit."""

    model_config = ConfigDict(extra="forbid")

    device_id: str
    kind: Literal["load", "pv", "battery"]
    bus_id: str
    rated_mw: float
    priority: Literal["critical", "important", "deferrable"] | None = None


class NetworkExport(BaseModel):
    """Static microgrid topology, operational limits, and 3D layout (network.json)."""

    model_config = ConfigDict(extra="forbid")

    network_kind: str = "ieee33_der"
    label: str = "simulation, quasi-static plant"
    buses: list[BusExport]
    lines: list[LineExport]
    devices: list[DeviceExport]
    limits: dict[str, float]


class FrameSnapshot(BaseModel):
    """One synchronized animation frame combining plant truth, belief, and twin preview."""

    model_config = ConfigDict(extra="forbid")

    frame_index: int = Field(ge=0)
    time_s: float = Field(ge=0.0)
    node: str
    event_type: str
    summary: str = ""
    fault_location: str | None = None
    true_bus_voltages_pu: dict[str, float] = Field(default_factory=dict)
    true_line_loading_pct: dict[str, float] = Field(default_factory=dict)
    true_switch_states: dict[str, bool] = Field(default_factory=dict)
    true_battery_soc: float = Field(default=0.65, ge=0.0, le=1.0)
    true_battery_power_mw: float = 0.0
    true_pv_output_mw: dict[str, float] = Field(default_factory=dict)
    true_unsupplied_loads: list[str] = Field(default_factory=list)
    true_islands: list[list[str]] = Field(default_factory=list)
    true_violations: list[Violation] = Field(default_factory=list)
    belief_bus_voltages_pu: dict[str, float] = Field(default_factory=dict)
    belief_switch_states: dict[str, bool] = Field(default_factory=dict)
    suspected_bad_sensors: list[str] = Field(default_factory=list)
    conflicts: list[Conflict] = Field(default_factory=list)
    twin_predicted_voltages_pu: dict[str, float] = Field(default_factory=dict)
    twin_passed: bool | None = None
    twin_violations: list[Violation] = Field(default_factory=list)


class EpisodeFramesExport(BaseModel):
    """Full frame sequence exported for one replayable episode (frames.json)."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str
    label: str = "simulation, quasi-static plant"
    fault_type: str
    fault_target: str
    fault_level: str
    proposer: str
    mismatch_scale: float
    robust_k: int
    frames: list[FrameSnapshot]


class LibraryEntry(BaseModel):
    """Index card metadata for one curated episode inside library.json."""

    model_config = ConfigDict(extra="forbid")

    episode_id: str
    title: str
    pair_id: str
    scenario_id: str
    seed: int
    system_id: str
    fault_type: str
    fault_target: str
    fault_level: str
    proposer: str
    restored_load_fraction: float
    time_to_90_s: float
    unsafe_actions: int
    infeasible_actions: int
    rollbacks: int
    escalated: bool
    config_hash: str
    highlight_tags: list[str] = Field(default_factory=list)


class LibraryExport(BaseModel):
    """Curated library manifest served at GET /api/library (library.json)."""

    model_config = ConfigDict(extra="forbid")

    label: str = "simulation, quasi-static plant"
    episodes: list[LibraryEntry]


class MetricCIExport(BaseModel):
    """Aggregated metric row with 95% percentile bootstrap confidence interval."""

    model_config = ConfigDict(extra="forbid")

    group: dict[str, str | float | int]
    metric: str
    mean: float
    ci_low: float
    ci_high: float
    n_samples: int


class ExperimentExport(BaseModel):
    """Exported summary for one research question (experiments/<rq>.json)."""

    model_config = ConfigDict(extra="forbid")

    rq_id: str
    title: str
    config_path: str
    config_hash: str
    seed_range: str
    n_rows: int
    label: str = "simulation, quasi-static plant"
    metrics: list[MetricCIExport]


class LiveRunRequest(BaseModel):
    """Validated payload accepted by POST /api/runs to launch a live episode."""

    model_config = ConfigDict(extra="forbid")

    seed: int = Field(default=10002, ge=0)
    system_id: Literal["B1", "B2", "B3", "B4", "B5"] = "B5"
    fault_type: Literal[
        "line_fault", "breaker_failure", "pv_trip", "battery_derate", "grid_loss"
    ] = "line_fault"
    fault_level: Literal["none", "low", "medium", "high"] = "medium"
    proposer: Literal["heuristic", "noisy", "llm"] = "noisy"
    mismatch_scale: float = Field(default=1.0, ge=0.0, le=3.0)
    robust_k: int = Field(default=1, ge=1, le=7)
    operator_delay_s: float = Field(default=60.0, ge=0.0, le=600.0)


class EpisodeBundleExport(BaseModel):
    """Combined API payload returned by GET /api/episodes/{id}."""

    model_config = ConfigDict(extra="forbid")

    result: EpisodeResult
    frames: EpisodeFramesExport
    trace: list[dict[str, Any]]
