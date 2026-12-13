"""Robust K-sample verifier checking plans across an ensemble of perturbed digital twins."""

from collections.abc import Callable

from twinguard.grid.backend import GridBackend, NetworkConfig
from twinguard.grid.limits import Limits
from twinguard.schemas import BeliefState, Plan, VerifyResult
from twinguard.twin.mismatch import MismatchConfig, sample_perturbation
from twinguard.twin.twin import DigitalTwin
from twinguard.twin.verifier import SequentialVerifier, Verifier


class RobustVerifier(Verifier):
    """Runs SequentialVerifier across K perturbed twins and accepts if quorum passes."""

    def __init__(
        self,
        backend_factory: Callable[[], GridBackend],
        base_config: NetworkConfig,
        mismatch_config: MismatchConfig,
        k_samples: int = 5,
        accept_fraction: float = 1.0,
        limits: Limits | None = None,
        seed: int = 0,
    ) -> None:
        if k_samples < 1:
            raise ValueError(f"k_samples must be >= 1, got {k_samples}.")
        if not 0.0 < accept_fraction <= 1.0:
            raise ValueError(f"accept_fraction must be in (0, 1], got {accept_fraction}.")
        self._backend_factory = backend_factory
        self._base_config = base_config
        self._mismatch_config = mismatch_config
        self._k_samples = k_samples
        self._accept_fraction = accept_fraction
        self._limits = limits
        self._seed = seed

    def verify(self, belief: BeliefState, plan: Plan) -> VerifyResult:
        """Verify plan on K perturbed twins; pass only if required fraction passes."""
        results: list[VerifyResult] = []
        for idx in range(self._k_samples):
            sample_seed = self._seed + idx * 1009
            perturbation = sample_perturbation(self._mismatch_config, seed=sample_seed)
            twin = DigitalTwin(
                backend=self._backend_factory(),
                base_config=self._base_config,
                limits=self._limits,
                perturbation=perturbation,
                seed=sample_seed,
            )
            results.append(SequentialVerifier(twin).verify(belief, plan))

        pass_count = sum(1 for r in results if r.passed)
        passed = (pass_count / self._k_samples) >= self._accept_fraction
        first_failure = next((r for r in results if not r.passed), None)
        representative = results[0] if passed or first_failure is None else first_failure

        min_margin = min(r.min_margin for r in results)
        avg_restored = sum(r.predicted_restored_load_mw for r in results) / len(results)
        return VerifyResult(
            passed=passed,
            failed_step=None if passed else representative.failed_step,
            violations=[] if passed else representative.violations,
            predicted_restored_load_mw=avg_restored,
            min_margin=min_margin,
            per_step_predictions=representative.per_step_predictions,
        )
