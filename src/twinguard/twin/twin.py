"""Digital twin wrapper synced strictly from BeliefState and a GridBackend."""

import random

from twinguard.grid.backend import GridBackend, NetworkConfig, PowerFlowResult
from twinguard.grid.limits import Limits, check_limits
from twinguard.schemas import Action, BeliefState, Violation
from twinguard.twin.mismatch import TwinPerturbation


class DigitalTwin:
    """Imperfect copy of the microgrid used for verify-before-execute checks."""

    def __init__(
        self,
        backend: GridBackend,
        base_config: NetworkConfig,
        limits: Limits | None = None,
        perturbation: TwinPerturbation | None = None,
        seed: int = 0,
    ) -> None:
        self._backend = backend
        self._base_config = base_config
        self._limits = limits or Limits(
            gfm_rating_mva=base_config.gfm_rating_mva,
            protection_current_pu=base_config.protection_current_pu,
            require_radial=base_config.require_radial,
        )
        self._perturbation = perturbation or TwinPerturbation()
        self._seed = seed

    def sync_from_belief(self, belief: BeliefState) -> None:
        """Rebuild the twin's grid model from the agent's BeliefState plus perturbation."""
        perturbed_cfg = self._base_config.model_copy(
            update={
                "load_scale": self._base_config.load_scale * self._perturbation.load_factor,
                "pv_scale": self._base_config.pv_scale * self._perturbation.pv_factor,
                "battery_soc_init": belief.battery_soc,
            }
        )
        self._backend.load_network(perturbed_cfg)
        if self._perturbation.impedance_factor != 1.0 and hasattr(self._backend, "scale_impedance"):
            self._backend.scale_impedance(self._perturbation.impedance_factor)

        rng = random.Random(self._seed)
        for sw_id, sw_belief in sorted(belief.switch_status.items()):
            # Simulate stale switch status mismatch when configured.
            if (
                self._perturbation.stale_switch_prob > 0.0
                and rng.random() < self._perturbation.stale_switch_prob
            ):
                continue
            try:
                self._backend.set_switch(sw_id, sw_belief.closed)
            except KeyError:
                continue

    def step(self, action: Action) -> tuple[PowerFlowResult, list[Violation]]:
        """Apply one action to the twin, solve power flow, and return violations."""
        try:
            if action.kind == "switch":
                self._backend.set_switch(action.target_id, bool(action.value))
            elif action.kind == "dispatch":
                self._backend.set_dispatch(action.target_id, float(action.value))
            elif action.kind == "shed":
                self._backend.shed_load(action.target_id, float(action.value))
            else:
                return (
                    PowerFlowResult(converged=False, error=f"unknown_kind:{action.kind}"),
                    [
                        Violation(
                            kind="unknown_action", element_id=action.target_id, value=0.0, limit=1.0
                        )
                    ],
                )
        except (KeyError, ValueError) as exc:
            return (
                PowerFlowResult(converged=False, error=str(exc)),
                [
                    Violation(
                        kind="infeasible_action", element_id=action.target_id, value=0.0, limit=1.0
                    )
                ],
            )

        result = self._backend.run_power_flow()
        violations = check_limits(result, self._limits)
        return result, violations

    def compute_min_margin(self, result: PowerFlowResult) -> float:
        """Compute the tightest normalized margin across voltage, thermal, and GFM limits."""
        if not result.converged:
            return -1.0
        margins: list[float] = []
        for v_pu in result.bus_voltages_pu.values():
            margins.append(v_pu - self._limits.v_min_pu)
            margins.append(self._limits.v_max_pu - v_pu)
        for pct in result.line_loading_pct.values():
            margins.append((self._limits.thermal_max_pct - pct) / 100.0)
        for mva in result.gfm_loading_mva.values():
            margins.append(self._limits.gfm_rating_mva - mva)
        if not margins:
            return 0.0
        return min(margins)
