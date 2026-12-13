"""Seeded diurnal load and solar clear-sky trace generators (no heavy external deps)."""

import math
import random

from pydantic import BaseModel, ConfigDict, Field


class TracePoint(BaseModel):
    """Single time-step scaling factors for load and PV generation."""

    model_config = ConfigDict(extra="forbid")

    hour_of_day: float = Field(ge=0.0, lt=24.0)
    load_scale: float = Field(gt=0.0)
    pv_scale: float = Field(ge=0.0)


def generate_trace_point(hour_of_day: float, seed: int) -> TracePoint:
    """Generate a reproducible load and solar scaling point for the given hour and seed."""
    rng = random.Random(seed)
    wrapped_hour = hour_of_day % 24.0

    # Clear-sky bell curve between 06:00 and 18:00 with light cloud noise.
    if 6.0 <= wrapped_hour <= 18.0:
        solar_base = math.sin(math.pi * (wrapped_hour - 6.0) / 12.0)
        solar_noise = rng.gauss(0.0, 0.05)
        pv_scale = max(0.0, min(1.15, solar_base + solar_noise))
    else:
        pv_scale = 0.0

    # Two-peak synthetic residential/commercial feeder load profile.
    morning_peak = 0.25 * math.exp(-0.5 * ((wrapped_hour - 9.0) / 2.2) ** 2)
    evening_peak = 0.35 * math.exp(-0.5 * ((wrapped_hour - 19.0) / 2.5) ** 2)
    load_base = 0.65 + morning_peak + evening_peak
    load_noise = rng.gauss(0.0, 0.03)
    load_scale = max(0.4, min(1.25, load_base + load_noise))

    return TracePoint(hour_of_day=wrapped_hour, load_scale=load_scale, pv_scale=pv_scale)
