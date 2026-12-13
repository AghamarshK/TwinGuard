"""Deterministic per-component seed derivation from a single scenario seed."""

import hashlib
from typing import Literal

SeedSplit = Literal["dev", "tuning", "eval"]

COMPONENT_NAMES: tuple[str, ...] = (
    "traces",
    "sensors",
    "tools",
    "actuation",
    "mismatch",
    "proposer",
)


def derive_seed(scenario_seed: int, component: str) -> int:
    """Derive a reproducible 32-bit child seed for one component from a scenario seed."""
    if scenario_seed < 0:
        raise ValueError(f"scenario_seed must be non-negative, got {scenario_seed}.")
    if not component:
        raise ValueError("component name must be a non-empty string.")
    digest = hashlib.sha256(f"{scenario_seed}:{component}".encode()).digest()
    return int.from_bytes(digest[:4], byteorder="big", signed=False)


def derive_component_seeds(scenario_seed: int) -> dict[str, int]:
    """Return a mapping of all standard TwinGuard components to deterministic child seeds."""
    seeds: dict[str, int] = {}
    for name in COMPONENT_NAMES:
        seeds[name] = derive_seed(scenario_seed, name)
    return seeds


def classify_seed_split(scenario_seed: int) -> SeedSplit:
    """Classify a scenario seed into dev (0-999), tuning (1000-1999), or eval (>=10000)."""
    if 0 <= scenario_seed <= 999:
        return "dev"
    if 1000 <= scenario_seed <= 1999:
        return "tuning"
    if scenario_seed >= 10000:
        return "eval"
    raise ValueError(
        f"Seed {scenario_seed} falls in the unassigned gap (2000-9999). "
        "Use 0-999 for dev, 1000-1999 for tuning, or >=10000 for eval."
    )
