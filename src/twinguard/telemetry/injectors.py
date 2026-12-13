"""Fault-injection configuration models and loader for sensors and tools."""

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

FaultLevel = Literal["none", "low", "medium", "high"]


class SensorFaultConfig(BaseModel):
    """Parameters for sensor-level measurement corruption."""

    model_config = ConfigDict(extra="forbid")

    noise_sigma_v_pu: float = Field(default=0.0, ge=0.0)
    noise_sigma_p_mw: float = Field(default=0.0, ge=0.0)
    dropout_prob: float = Field(default=0.0, ge=0.0, le=1.0)
    stuck_at_prob: float = Field(default=0.0, ge=0.0, le=1.0)
    stuck_at_duration_steps: int = Field(default=0, ge=0)
    bias_v_pu: float = Field(default=0.0, ge=0.0)
    delay_s: float = Field(default=0.0, ge=0.0)


class ToolFaultConfig(BaseModel):
    """Parameters for tool-layer communication and execution faults."""

    model_config = ConfigDict(extra="forbid")

    timeout_prob: float = Field(default=0.0, ge=0.0, le=1.0)
    stale_prob: float = Field(default=0.0, ge=0.0, le=1.0)
    contradictory_prob: float = Field(default=0.0, ge=0.0, le=1.0)
    silent_failure_prob: float = Field(default=0.0, ge=0.0, le=1.0)
    base_latency_s: float = Field(default=0.2, ge=0.0)


class FaultInjectionConfig(BaseModel):
    """Combined sensor and tool fault-injection configuration."""

    model_config = ConfigDict(extra="forbid")

    level: FaultLevel = "none"
    sensors: SensorFaultConfig = Field(default_factory=SensorFaultConfig)
    tools: ToolFaultConfig = Field(default_factory=ToolFaultConfig)


def load_fault_config(path: str | Path) -> FaultInjectionConfig:
    """Load and validate a fault-injection YAML config file."""
    cfg_path = Path(path)
    raw = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Fault config {cfg_path} must be a YAML mapping.")
    return FaultInjectionConfig.model_validate(raw)
