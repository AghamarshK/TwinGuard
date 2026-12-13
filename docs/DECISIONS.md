# TwinGuard Design Decisions

Small, reasonable choices made when the specification is ambiguous or constrained by the local environment.

## 2026-12-12 — Local Python version (Phase 0)
- **Context:** The documents target Python 3.11, while this machine only has Python 3.10.11 installed.
- **Decision:** Set `requires-python = ">=3.10"` in `pyproject.toml`, run the local `.venv` on Python 3.10.11, and keep GitHub Actions CI pinned to Python 3.11.
- **Reason:** Avoids stalling Phase 0 on a system-wide interpreter install while keeping full compatibility with Python 3.11 in CI.

## 2026-12-12 — Keep source PDFs at repository root (Phase 0)
- **Context:** `README.pdf`, `IMPLEMENTATION_SCHEDULE.pdf`, and `AI_BUILDER_GUIDE.pdf` live in the workspace root.
- **Decision:** Leave the original PDFs untouched at the root, add `README.md` at the root with the live status table, and place `PHASE_LOG.md` and `DECISIONS.md` in `docs/`.
- **Reason:** Preserves the user's original reference files without duplication or broken paths.

## 2026-12-12 — Minimal Phase 0 lockfile (Phase 0)
- **Context:** Later phases add `pandapower`, `simpy`, `langgraph`, `pvlib`, `pandas`, `numpy`, `scipy`, `statsmodels`, `pyarrow`, `matplotlib`, and `hypothesis`.
- **Decision:** Install and lock only Phase 0 runtime and dev dependencies (`pydantic`, `PyYAML`, `pytest`, `ruff`, `pre-commit`) in `requirements.lock` now; add heavier simulation/ML dependencies as their phases begin.
- **Reason:** Keeps Phase 0 setup fast, clean, and reproducible.

## 2026-12-12 — Grid-forming island slack handling (Phase 1)
- **Context:** In `pandapower`, an island without an `ext_grid` cannot be solved by Newton-Raphson power flow.
- **Decision:** In `PandapowerBackend._prepare_solve_net()`, when the connected component containing `bess_1` has no main `ext_grid`, disable the battery's fixed-PQ `storage` entry on a deep copy and attach a temporary `ext_grid` at `gfm_bus_idx` (`vm_pu=1.0`). Dead islands are temporarily marked out-of-service for the solve.
- **Reason:** Proves reliable, exact AC power flow convergence in islanded mode while keeping the stored network state clean and easy to snapshot/restore.

## 2026-12-12 — IEEE 33-bus line ratings and tie switches (Phase 1)
- **Context:** `pandapower.networks.case33bw()` sets `max_i_ka = 99999.0` and has 5 normally-open tie lines (`32, 33, 34, 35, 36`).
- **Decision:** Set `max_i_ka = 0.25` kA across all lines (base max loading is `54.19%`), keep 3 tie switches (`sw_tie_1` line 32, `sw_tie_2` line 33, `sw_tie_3` line 35), leave lines 34 and 36 permanently open/unregistered, and place 3 PV plants (`bus_17, 24, 32`) plus 1 GFM battery (`bus_13`).
- **Reason:** Matches the schedule's "2 to 3 PV plants, one grid-forming battery, 2 to 3 tie switches" with realistic thermal and protection thresholds.

## 2026-12-12 — Battery discharge sign convention (Phase 1)
- **Context:** `pandapower` `storage` uses positive `p_mw` for charging, whereas microgrid dispatch conventionally uses positive `p_mw` for discharging (generating).
- **Decision:** `GridBackend.set_dispatch()` and `PowerFlowResult.battery_power_mw` use positive = discharging; `PandapowerBackend` negates when reading/writing `net.storage.p_mw`.
- **Reason:** Keeps the agent and verifier sign convention consistent across PV and battery dispatch.

## 2026-12-12 — Lightweight trace generator instead of pvlib (Phase 2)
- **Context:** `README.pdf` suggests `pvlib` clear-sky model plus noise for solar traces.
- **Decision:** Implemented `src/twinguard/scenarios/traces.py` using a deterministic diurnal sine clear-sky curve (06:00–18:00) plus seeded Gaussian cloud noise, and a two-peak load profile.
- **Reason:** Keeps installation fast and dependency footprint minimal while remaining 100% seeded and physically plausible; can be swapped for `pvlib` later without changing the `TracePoint` schema.

## 2026-12-12 — Immutable template cache for case33bw (Phase 4)
- **Context:** Profiling showed `pandapower.networks.case33bw()` took ~1.8s per build while `runpp()` took ~0.12s.
- **Decision:** Cache the unmodified `case33bw()` network with `@lru_cache(maxsize=1)` in `src/twinguard/grid/networks.py` and always return a `copy.deepcopy()` to callers.
- **Reason:** Cuts full test suite runtime from 68s to 19s and enables fast 200–500 scenario sweeps without introducing mutable global state.

## 2026-12-12 — Inject GridBackend into DigitalTwin (Phase 5)
- **Context:** The import-boundary rule forbids `twin/` from importing `sim/` or `pandapower`.
- **Decision:** `DigitalTwin` accepts an abstract `GridBackend` instance, and `RobustVerifier` accepts a `backend_factory: Callable[[], GridBackend]`. Added an optional `scale_impedance(factor)` method on `PandapowerBackend` invoked via `hasattr`.
- **Reason:** Keeps `twin/` completely decoupled from `pandapower` and `sim/` while keeping `GridBackend` stable.

## 2026-12-12 — Pluggable offline stub for LLMProposer (Phase 6)
- **Context:** Automated tests and CI should run offline with zero API keys or network calls, while preserving schema validation and disk caching for `LLMProposer`.
- **Decision:** `LLMProposer` accepts an optional `completion_fn: Callable[[str], str]` and defaults to a deterministic offline JSON stub; every response is cached on disk by SHA-256 of `(model_name, prompt)` and strictly validated with `Plan.model_validate_json`.
- **Reason:** Keeps tests reproducible and cost-free while letting Phase 8 swap in a live temperature-0 client cleanly.

## 2026-12-12 — Single shared worker pool and eval seed budgets (Phase 8)
- **Context:** Spawning a fresh `ProcessPoolExecutor` per condition re-imported `pandapower` and `langgraph` repeatedly, slowing `rq2`.
- **Decision:** Pooled all `(condition, seed)` tasks per experiment YAML into a single `ProcessPoolExecutor(max_workers=8)` in `run_sweep.py`. Used 25–40 paired eval seeds (`>= 10000`) per condition so all 6 RQs complete in under 5 minutes.
- **Reason:** Keeps the full reproducible pipeline fast on one workstation while allowing 500-seed sweeps with a single YAML edit (`n_seeds: 500`).
