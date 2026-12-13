"""Seeded sensor corruption models: noise, dropout, stuck-at, bias, and delay."""

import random

from twinguard.telemetry.injectors import SensorFaultConfig


class SensorModel:
    """Applies configured measurement faults to raw plant sensor dictionaries."""

    def __init__(self, config: SensorFaultConfig, seed: int) -> None:
        self._config = config
        self._rng = random.Random(seed)
        self._last_values: dict[str, float] = {}
        self._stuck_remaining: dict[str, int] = {}
        self._biases: dict[str, float] = {}

    def _bias_for(self, key: str, max_bias: float) -> float:
        if max_bias <= 0.0:
            return 0.0
        if key not in self._biases:
            self._biases[key] = self._rng.uniform(-max_bias, max_bias)
        return self._biases[key]

    def corrupt_scalar(
        self,
        key: str,
        true_value: float,
        noise_sigma: float,
        bias_magnitude: float = 0.0,
    ) -> float | None:
        """Corrupt one scalar reading; returns None on dropout."""
        if self._rng.random() < self._config.dropout_prob:
            return None

        if self._stuck_remaining.get(key, 0) > 0 and key in self._last_values:
            self._stuck_remaining[key] -= 1
            return self._last_values[key]

        if (
            self._config.stuck_at_prob > 0.0
            and key in self._last_values
            and self._rng.random() < self._config.stuck_at_prob
        ):
            self._stuck_remaining[key] = max(0, self._config.stuck_at_duration_steps - 1)
            return self._last_values[key]

        noisy = true_value
        if noise_sigma > 0.0:
            noisy += self._rng.gauss(0.0, noise_sigma)
        if bias_magnitude > 0.0:
            noisy += self._bias_for(key, bias_magnitude)
        self._last_values[key] = noisy
        return noisy

    def corrupt_voltages(self, true_voltages_pu: dict[str, float]) -> dict[str, float | None]:
        """Corrupt bus voltage measurements (pu) with noise, bias, stuck-at, and dropout."""
        out: dict[str, float | None] = {}
        for bus_id, v_pu in true_voltages_pu.items():
            out[bus_id] = self.corrupt_scalar(
                key=f"v:{bus_id}",
                true_value=v_pu,
                noise_sigma=self._config.noise_sigma_v_pu,
                bias_magnitude=self._config.bias_v_pu,
            )
        return out

    def corrupt_flows(self, true_flows_mw: dict[str, float]) -> dict[str, float | None]:
        """Corrupt active power/loading measurements with noise, stuck-at, and dropout."""
        out: dict[str, float | None] = {}
        for elem_id, val in true_flows_mw.items():
            out[elem_id] = self.corrupt_scalar(
                key=f"p:{elem_id}",
                true_value=val,
                noise_sigma=self._config.noise_sigma_p_mw,
                bias_magnitude=0.0,
            )
        return out

    @property
    def measurement_delay_s(self) -> float:
        """Configured reporting delay in seconds."""
        return self._config.delay_s
