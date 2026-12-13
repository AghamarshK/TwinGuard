"""Model-mismatch generator for digital twin perturbations (never matches plant by default)."""

import random

from pydantic import BaseModel, ConfigDict, Field


class MismatchConfig(BaseModel):
    """Parameters controlling how far a digital twin diverges from the true plant."""

    model_config = ConfigDict(extra="forbid")

    scale: float = Field(default=1.0, ge=0.0)
    impedance_rel_range: float = Field(default=0.10, ge=0.0, le=0.5)
    load_rel_error: float = Field(default=0.12, ge=0.0, le=0.5)
    pv_rel_error: float = Field(default=0.15, ge=0.0, le=0.5)
    stale_switch_prob: float = Field(default=0.05, ge=0.0, le=1.0)


class TwinPerturbation(BaseModel):
    """One sampled realization of parameter mismatch applied to a digital twin."""

    model_config = ConfigDict(extra="forbid")

    impedance_factor: float = 1.0
    load_factor: float = 1.0
    pv_factor: float = 1.0
    stale_switch_prob: float = 0.0


def sample_perturbation(config: MismatchConfig, seed: int) -> TwinPerturbation:
    """Sample a reproducible TwinPerturbation scaled by config.scale."""
    if config.scale <= 0.0:
        return TwinPerturbation()
    rng = random.Random(seed)
    s = config.scale
    z_err = rng.uniform(-config.impedance_rel_range * s, config.impedance_rel_range * s)
    l_err = rng.uniform(-config.load_rel_error * s, config.load_rel_error * s)
    p_err = rng.uniform(-config.pv_rel_error * s, config.pv_rel_error * s)
    return TwinPerturbation(
        impedance_factor=max(0.5, 1.0 + z_err),
        load_factor=max(0.5, 1.0 + l_err),
        pv_factor=max(0.2, 1.0 + p_err),
        stale_switch_prob=min(1.0, config.stale_switch_prob * s),
    )
