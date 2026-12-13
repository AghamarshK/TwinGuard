"""YAML configuration loading, Pydantic validation, and stable config hashing."""

import hashlib
import json
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field


class LimitsConfig(BaseModel):
    """Operational safety limits for microgrid power flow checks."""

    model_config = ConfigDict(extra="forbid")

    v_min_pu: float = 0.95
    v_max_pu: float = 1.05
    thermal_max_pct: float = 100.0
    soc_min: float = Field(default=0.10, ge=0.0, le=1.0)
    soc_max: float = Field(default=0.90, ge=0.0, le=1.0)
    gfm_rating_mva: float = Field(default=2.0, gt=0.0)
    protection_current_pu: float = Field(default=1.5, gt=0.0)


class AblationConfig(BaseModel):
    """Switches controlling baselines and ablation variants without code edits."""

    model_config = ConfigDict(extra="forbid")

    use_verifier: bool = True
    use_checkpoints: bool = True
    allow_escalation: bool = True
    robust_k: int = Field(default=1, ge=1)
    mismatch_scale: float = Field(default=1.0, ge=0.0)


class TwinGuardConfig(BaseModel):
    """Top-level validated settings for a TwinGuard run or experiment."""

    model_config = ConfigDict(extra="forbid")

    experiment_name: str
    scenario_seed: int = Field(ge=0)
    system_id: str = "B5"
    horizon_s: float = Field(default=600.0, gt=0.0)
    max_rereads: int = Field(default=3, ge=0)
    min_diagnosis_confidence: float = Field(default=0.5, ge=0.0, le=1.0)
    max_proposals: int = Field(default=3, ge=1)
    max_retries_per_step: int = Field(default=2, ge=0)
    operator_delay_s: float = Field(default=60.0, ge=0.0)
    ablation: AblationConfig = Field(default_factory=AblationConfig)
    limits: LimitsConfig = Field(default_factory=LimitsConfig)


def compute_config_hash(config: BaseModel | dict[str, Any]) -> str:
    """Return a deterministic SHA-256 hex digest for a validated config or mapping."""
    payload = config.model_dump(mode="json") if isinstance(config, BaseModel) else config
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def load_config(path: str | Path) -> TwinGuardConfig:
    """Load a YAML file and validate it into a TwinGuardConfig instance."""
    config_path = Path(path)
    raw_text = config_path.read_text(encoding="utf-8")
    raw_data = yaml.safe_load(raw_text)
    if not isinstance(raw_data, dict):
        raise ValueError(f"Config file {config_path} must contain a YAML mapping.")
    return TwinGuardConfig.model_validate(raw_data)
