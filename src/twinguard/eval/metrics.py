"""Restoration, safety, and verifier metrics computed over EpisodeResult collections."""

from twinguard.schemas import EpisodeResult


def compute_restoration_metrics(
    initial_served_mw: float,
    final_served_mw: float,
    total_load_mw: float,
    recovery_time_s: float,
    horizon_s: float,
) -> tuple[float, float, float]:
    """Return (restored_load_fraction, energy_not_served_mwh, time_to_90_s)."""
    if total_load_mw <= 0.0:
        return 1.0, 0.0, 0.0

    restored_fraction = max(0.0, min(1.0, final_served_mw / total_load_mw))
    t_rec = max(0.0, min(horizon_s, recovery_time_s))
    unserved_before_mw = max(0.0, total_load_mw - initial_served_mw)
    unserved_after_mw = max(0.0, total_load_mw - final_served_mw)
    ens_mwh = (unserved_before_mw * t_rec + unserved_after_mw * (horizon_s - t_rec)) / 3600.0
    time_to_90_s = t_rec if restored_fraction >= 0.90 else horizon_s
    return restored_fraction, ens_mwh, time_to_90_s


def summarize_results(results: list[EpisodeResult]) -> dict[str, float]:
    """Compute mean summary statistics for a homogeneous list of EpisodeResult records."""
    if not results:
        return {}
    n = len(results)
    unsafe_ep = sum(1 for r in results if r.unsafe_actions > 0)
    return {
        "n_episodes": float(n),
        "mean_restored_fraction": sum(r.restored_load_fraction for r in results) / n,
        "mean_ens_mwh": sum(r.energy_not_served_mwh for r in results) / n,
        "mean_time_to_90_s": sum(r.time_to_90_s for r in results) / n,
        "mean_unsafe_actions": sum(r.unsafe_actions for r in results) / n,
        "unsafe_episode_rate": unsafe_ep / n,
        "mean_infeasible_actions": sum(r.infeasible_actions for r in results) / n,
        "mean_rollbacks": sum(r.rollbacks for r in results) / n,
        "escalation_rate": sum(1 for r in results if r.escalated) / n,
    }
