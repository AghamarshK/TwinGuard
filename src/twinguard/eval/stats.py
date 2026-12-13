"""Seeded bootstrap confidence intervals and paired system comparisons."""

import numpy as np
from pydantic import BaseModel, ConfigDict


class BootstrapCI(BaseModel):
    """Point estimate and percentile bootstrap confidence interval."""

    model_config = ConfigDict(extra="forbid")

    mean: float
    ci_low: float
    ci_high: float
    n_samples: int
    confidence: float


def bootstrap_ci(
    values: list[float],
    n_resamples: int = 2000,
    confidence: float = 0.95,
    seed: int = 0,
) -> BootstrapCI:
    """Compute a deterministic percentile bootstrap CI for the sample mean."""
    if not values:
        raise ValueError("values must be non-empty.")
    arr = np.asarray(values, dtype=float)
    n = len(arr)
    mean_val = float(np.mean(arr))
    if n == 1 or float(np.std(arr)) == 0.0:
        return BootstrapCI(
            mean=mean_val,
            ci_low=mean_val,
            ci_high=mean_val,
            n_samples=n,
            confidence=confidence,
        )

    rng = np.random.default_rng(seed)
    indices = rng.integers(0, n, size=(n_resamples, n))
    boot_means = np.mean(arr[indices], axis=1)
    alpha = (1.0 - confidence) / 2.0
    low = float(np.quantile(boot_means, alpha))
    high = float(np.quantile(boot_means, 1.0 - alpha))
    return BootstrapCI(
        mean=mean_val,
        ci_low=low,
        ci_high=high,
        n_samples=n,
        confidence=confidence,
    )


def paired_diff_ci(
    system_a: list[float],
    system_b: list[float],
    n_resamples: int = 2000,
    confidence: float = 0.95,
    seed: int = 0,
) -> BootstrapCI:
    """Compute a bootstrap CI on the paired difference (system_a - system_b)."""
    if len(system_a) != len(system_b):
        raise ValueError(
            f"Paired comparison requires equal lengths, got {len(system_a)} vs {len(system_b)}."
        )
    diffs = [a - b for a, b in zip(system_a, system_b, strict=True)]
    return bootstrap_ci(diffs, n_resamples=n_resamples, confidence=confidence, seed=seed)
