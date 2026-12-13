"""Weighted least-squares (WLS) voltage estimator with largest-normalized-residual detection."""

from dataclasses import dataclass, field

import numpy as np


@dataclass
class WLSEstimate:
    """Output of a WLS voltage estimation pass with bad-data flagging."""

    estimated_values: dict[str, float] = field(default_factory=dict)
    residuals: dict[str, float] = field(default_factory=dict)
    bad_sensors: list[str] = field(default_factory=list)


def estimate_bus_voltages_wls(
    readings_by_bus: dict[str, list[float | None]],
    measurement_sigma: float = 0.01,
    lnr_threshold: float = 3.0,
) -> WLSEstimate:
    """Estimate bus voltages from repeated noisy readings using WLS and LNR bad-data detection.

    When multiple readings exist for a bus, each reading contributes a row to the linear
    measurement model z = H x + e with H = [1, ..., 1]^T. The largest normalized residual
    identifies outlier/biased/stuck measurements relative to the consensus estimate.
    """
    sigma = max(measurement_sigma, 1e-4)
    estimate = WLSEstimate()

    for bus_id, raw_list in readings_by_bus.items():
        valid = [float(val) for val in raw_list if val is not None]
        if not valid:
            continue

        z = np.array(valid, dtype=float)
        n = len(z)
        weights = np.full(n, 1.0 / (sigma * sigma), dtype=float)
        x_hat = float(np.sum(weights * z) / np.sum(weights))

        # Iterative LNR screening when at least 3 samples exist; robust median fallback for 2.
        if n >= 3:
            active = np.ones(n, dtype=bool)
            for _ in range(n - 1):
                z_act = z[active]
                w_act = weights[active]
                x_hat = float(np.sum(w_act * z_act) / np.sum(w_act))
                res = z_act - x_hat
                # Diagonal of residual sensitivity matrix S = I - H (H^T W H)^-1 H^T W.
                s_diag = 1.0 - (w_act / np.sum(w_act))
                r_std = np.sqrt(np.maximum(s_diag, 1e-12)) * sigma
                norm_res = np.abs(res) / r_std
                worst_local = int(np.argmax(norm_res))
                if float(norm_res[worst_local]) > lnr_threshold and int(active.sum()) > 2:
                    active_indices = np.flatnonzero(active)
                    active[active_indices[worst_local]] = False
                    if bus_id not in estimate.bad_sensors:
                        estimate.bad_sensors.append(bus_id)
                else:
                    break
            z_final = z[active]
            x_hat = float(np.mean(z_final))
            max_abs_res = float(np.max(np.abs(z - x_hat)))
        elif n == 2:
            diff = abs(float(z[0] - z[1]))
            max_abs_res = diff / 2.0
            if diff / (sigma * np.sqrt(2.0)) > lnr_threshold:
                estimate.bad_sensors.append(bus_id)
        else:
            max_abs_res = 0.0

        estimate.estimated_values[bus_id] = x_hat
        estimate.residuals[bus_id] = max_abs_res

    return estimate


def detect_voltage_outliers_lnr(
    voltages_pu: dict[str, float | None],
    nominal_pu: float = 1.0,
    sigma_pu: float = 0.015,
    lnr_threshold: float = 3.5,
) -> tuple[dict[str, float], list[str]]:
    """Run spatial WLS consistency check across all buses in a single snapshot."""
    valid_items = [(b, float(v)) for b, v in voltages_pu.items() if v is not None]
    if not valid_items:
        return {}, []

    buses = [b for b, _ in valid_items]
    z = np.array([v for _, v in valid_items], dtype=float)
    median_v = float(np.median(z)) if len(z) >= 3 else nominal_pu
    sigma = max(sigma_pu, 1e-4)

    estimated: dict[str, float] = {}
    bad_sensors: list[str] = []
    for bus_id, value in zip(buses, z, strict=True):
        # Flag physically impossible or extreme single-bus readings relative to feeder median.
        if value < 0.70 or value > 1.30:
            bad_sensors.append(bus_id)
            estimated[bus_id] = median_v
            continue
        if len(z) >= 3:
            norm_res = abs(value - median_v) / sigma
            if norm_res > lnr_threshold and (value < 0.85 or value > 1.15):
                bad_sensors.append(bus_id)
                estimated[bus_id] = median_v
                continue
        estimated[bus_id] = float(value)

    return estimated, bad_sensors
