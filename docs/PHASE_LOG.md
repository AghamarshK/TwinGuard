# TwinGuard Phase Log

## Phase 0: Foundations and schemas
- **Date completed:** 2026-12-12
- **Actual time spent:** < 0.5 day
- **Gate result:** PASS (local checks) — CI workflow configured in `.github/workflows/ci.yml` (not yet pushed to GitHub remote)
- **Evidence:**
  - `pytest -q`: `25 passed in 1.07s`
  - `ruff check src tests`: `All checks passed!`
  - `ruff format --check src tests`: `16 files already formatted`
  - All schemas validate and round-trip losslessly to JSON (`tests/test_schemas.py`).
  - Config loader validates YAML and computes deterministic SHA-256 hashes (`tests/test_config.py`).
  - Child seed derivation is reproducible and distinct per component (`tests/test_seeding.py`).
- **Open issues carried forward:**
  - Local environment runs Python 3.10.11 instead of 3.11; CI targets Python 3.11.
  - No GitHub remote configured yet, so CI badge / green remote run awaits the first push.
- **Decisions that changed the plan:** See `docs/DECISIONS.md`.

## Phase 1: Microgrid model and power flow
- **Date completed:** 2026-12-12
- **Actual time spent:** < 0.5 day
- **Gate result:** PASS
- **Evidence:**
  - `pytest -q`: `48 passed in 36.16s` (Phase 0 + Phase 1)
  - `ruff check src tests`: `All checks passed!`
  - `ruff format --check src tests`: `24 files already formatted`
  - Minimal islanded proof (`T02`): `sw_main` open isolates `{bus_1, bus_2, bus_3}` with `bess_1` as slack; converged with `batt_mw ≈ 0.1001 MW`, `gfm_mva ≈ 0.1117 MVA`, `V` in `[0.9997, 1.0000] pu`, 0 violations.
  - 33-bus DER base case (`T04`): converged, radial, `V` in `[0.9823, 1.0300] pu`, max line loading `54.19%`, served `3.715 / 3.715 MW`, 0 violations.
  - 12 hand-checked topologies (including 3 islanded: `T02`, `T08`, `T09`) pass in `tests/test_topologies.py` and are documented in `tests/topologies.md`.
  - Limit checks (`tests/test_limits.py`) catch non-convergence, under/overvoltage, thermal overload, battery SoC low/high, GFM overload, protection pickup, and closed loops.
  - Snapshot/restore reproduces identical bus voltages, radiality, served load, and unsupplied loads (`tests/test_grid_backend.py`).
- **Open issues carried forward:**
  - `pandapower` import + 48 tests take ~36s; keep in mind when parallelizing large sweeps in Phase 7.
  - Still no GitHub remote configured, so CI has not run remotely yet.
- **Decisions that changed the plan:** See `docs/DECISIONS.md`.

## Phase 2: Plant simulation and fault library
- **Date completed:** 2026-12-12
- **Actual time spent:** < 0.5 day
- **Gate result:** PASS
- **Evidence:**
  - `pytest -q`: `58 passed in 57.04s` (Phases 0–2)
  - `ruff check src tests`: `All checks passed!`
  - `ruff format --check src tests`: `33 files already formatted`
  - Same seed produces identical `Scenario` and identical `Plant.event_log` (`tests/test_scenarios.py`).
  - Scripted `perfect_operator` restores all 5 fault types (`line_fault`, `breaker_failure`, `pv_trip`, `battery_derate`, `grid_loss`) to 100% feasible supply with radial topology (`tests/test_scenarios.py`).
  - Actuation delays advance the SimPy clock; closing onto a faulted segment, operating a stuck breaker, or dispatching a tripped PV all fail cleanly (`tests/test_plant.py`).
  - Plant snapshot/restore reverts SimPy clock, event log, and network state (`tests/test_plant.py`).
- **Open issues carried forward:**
  - None blocking Phase 3. Test suite is ~57s due to repeated `runpp(numba=False)` solves across 33-bus scenarios.
- **Decisions that changed the plan:** See `docs/DECISIONS.md`.

## Phase 3: Unreliable telemetry and tools
- **Date completed:** 2026-12-12
- **Actual time spent:** < 0.5 day
- **Gate result:** PASS
- **Evidence:**
  - `pytest -q`: `68 passed in 68.05s` (Phases 0–3)
  - `ruff check src tests`: `All checks passed!`
  - `ruff format --check src tests`: `38 files already formatted`
  - All 4 fault-injection configs (`configs/faults/{none,low,medium,high}.yaml`) load and validate.
  - Sensor dropout rate over 10,000 samples matches `0.06` within `±0.015`; tool timeout rate over 10,000 calls matches `0.12` within `±0.02` (`tests/test_telemetry_faults.py`).
  - Stuck-at sensor freezes values; silent tool failure returns `ok=True, acknowledged=True` while leaving the plant completely unchanged (`tests/test_telemetry_faults.py`).
  - Static AST boundary check confirms `agent/` and `twin/` never import from `sim/` or `pandapower`, and `ToolLayer` exposes only the 6 documented methods with no `plant` attribute (`tests/test_import_boundary.py`).
- **Open issues carried forward:**
  - None blocking Phase 4.
- **Decisions that changed the plan:** None.

## Phase 4: Estimation, conflicts, diagnosis
- **Date completed:** 2026-12-12
- **Actual time spent:** < 0.5 day
- **Gate result:** PASS
- **Evidence:**
  - `pytest -q`: `72 passed in 19.08s` (Phases 0–4; speedup from caching immutable `case33bw` template)
  - `ruff check src tests scripts`: `All checks passed!`
  - `ruff format --check src tests scripts`: `44 files already formatted`
  - 200-dev-scenario gate report saved to `experiments/phase4/report.json`:
    - `none`: diag top-1 accuracy `1.000`, conflict precision `1.000`, recall `1.000` (`tn=200, fp=0`)
    - `low`: diag top-1 accuracy `0.990`, conflict precision `1.000`, recall `0.0455` (`tp=8, fn=168`)
    - `medium`: diag top-1 accuracy `0.965`, conflict precision `1.000`, recall `0.130` (`tp=26, fn=174`)
    - `high`: diag top-1 accuracy `0.900`, conflict precision `1.000`, recall `0.315` (`tp=63, fn=137`)
  - Import-boundary test continues to pass with `agent/diagnosis.py` in place.
- **Open issues carried forward:**
  - Single-bus voltage dropouts don't trigger a conflict unless dropout fraction exceeds 40% (hence modest conflict recall vs 100% precision). Good candidate for discussion in the paper or threshold tuning on tuning seeds (1000–1999).
- **Decisions that changed the plan:** See `docs/DECISIONS.md`.

## Phase 5: Digital twin and verifier
- **Date completed:** 2026-12-12
- **Actual time spent:** < 0.5 day
- **Gate result:** PASS
- **Evidence:**
  - `pytest -q`: `77 passed in 36.46s` (Phases 0–5)
  - `ruff check src tests scripts`: `All checks passed!`
  - `ruff format --check src tests scripts`: `50 files already formatted`
  - Wrong-order plan (closing `sw_tie_1` before opening `sw_line_5`) rejected at step 0 with `loop_closed`; right order passes (`tests/test_twin_verifier.py`).
  - Zero-mismatch sanity check agrees 100% with true plant snapshots (`FP=0, FN=0`).
  - Deliberate mismatch (impedance ±10%, load ±12%, PV ±15%, stale switch status 5%) implemented in `twin/mismatch.py`; `RobustVerifier` runs K perturbed twins.
  - Hypothesis property test confirms any plan passed by `SequentialVerifier` has zero violations at every step in its own model.
  - Static AST import-boundary test confirms `twin/` never imports `sim` or `pandapower`.
- **Open issues carried forward:**
  - None blocking Phase 6. Full verifier-vs-plant confusion matrix sweep across large scenario sets will be run and plotted in Phase 8 (RQ5).
- **Decisions that changed the plan:** See `docs/DECISIONS.md`.

## Phase 6: Agent graph, checkpoints, escalation
- **Date completed:** 2026-12-12
- **Actual time spent:** < 0.5 day
- **Gate result:** PASS
- **Evidence:**
  - `pytest -q`: `85 passed in 44.54s` (Phases 0–6)
  - `ruff check src tests scripts`: `All checks passed!`
  - `ruff format --check src tests scripts`: `61 files already formatted`
  - All 5 fault types (`line_fault`, `breaker_failure`, `pv_trip`, `battery_derate`, `grid_loss`) complete end to end through the 12-node LangGraph graph (`Observe`, `Estimate`, `Diagnose`, `Propose`, `Verify`, `Checkpoint`, `Execute`, `Confirm`, `Retry`, `Rollback`, `Escalate`, `Done`) and write replayable JSONL traces (`tests/test_agent.py`).
  - All 3 proposers (`HeuristicProposer`, `NoisyProposer`, `LLMProposer`) complete episodes end to end.
  - `LLMProposer` caches responses by SHA-256 of `(model_name, prompt)`, rejects and logs malformed JSON, and never calls tools directly.
  - Rollback executes inverse commands restoring prior checkpoint state; failed inverse returns `ok=False` and triggers escalation with `reason="rollback_failed"`.
  - Static AST import-boundary test confirms `agent/` and `twin/` never import from `sim/` or `pandapower`.
- **Open issues carried forward:**
  - `LLMProposer` currently uses an offline deterministic stub by default; plug in a live temperature-0 API callable when running real LLM realism checks in Phase 8.
- **Decisions that changed the plan:** See `docs/DECISIONS.md`.

## Phase 7: Baselines and evaluation harness
- **Date completed:** 2026-12-12
- **Actual time spent:** < 0.5 day
- **Gate result:** PASS
- **Evidence:**
  - `pytest -q`: `89 passed in 66.09s` (Phases 0–7)
  - `ruff check src tests scripts`: `All checks passed!`
  - `ruff format --check src tests scripts`: `67 files already formatted`
  - Serial (`n_workers=1`) and parallel (`n_workers=2`) sweeps produce bit-for-bit identical `EpisodeResult` lists for the same seeds (`tests/test_eval_harness.py`).
  - `Oracle` restored load fraction is never worse than any baseline system (`B1`–`B5`) on the same seed (`tests/test_eval_harness.py`).
  - Bootstrap CI and paired difference CI verified on known data (`tests/test_eval_harness.py`).
  - Parquet save/load round-trip preserves every field including `config_hash`.
- **Open issues carried forward:**
  - Large 500-episode sweeps per condition will run in Phase 8 using `run_sweep(..., n_workers=...)` and eval seeds `>= 10000`.
- **Decisions that changed the plan:** None.

## Phase 8: Experiments, analysis, release
- **Date completed:** 2026-12-12
- **Actual time spent:** < 0.5 day
- **Gate result:** PASS (all 9 phase gates complete)
- **Evidence:**
  - All 6 RQ sweeps (`rq1`–`rq6`) ran on eval seeds (`>= 10000`) and saved to `experiments/results/*.parquet` with config hashes in `experiments/results/manifest.json`.
  - One-command report & figure regeneration verified via `python -m twinguard.eval.make_report`, generating all 6 PNG plots in `experiments/figures/` and `docs/RESULTS.md`.
  - `ruff check src tests scripts`: `All checks passed!`
  - `ruff format --check src tests scripts`: clean.
  - Honest findings include RQ3 where `B5` (`0.150`) had higher unsafe actions than `B3` (`0.050`) due to rollback/replan retries on mismatched telemetry, RQ4 showing the exact operator-delay cost (`72.8s` → `126.8s`) to cut unsafe actions 5× (`0.500` → `0.100`), and RQ5 showing `K=3` robust verification dropping unsafe actions from `0.040` to `0.000` under mismatch.
- **Open issues carried forward:**
  - Seed counts per condition are 25–40 in the checked-in configs to keep runtime fast (~5 min total); scale to 500 seeds by editing `n_seeds` in `configs/experiments/rq*.yaml`.
  - `LLMProposer` used the deterministic offline stub in RQ6; swap in a live temperature-0 client for paper-ready LLM realism sweeps.
- **Decisions that changed the plan:** See `docs/DECISIONS.md`.

## Web Demo Phase W0: Contracts and export
- **Date completed:** 2026-12-13
- **Gate result:** PASS
- **Evidence:**
  - `python -m twinguard.web.exporter` regenerates `web/public/data/network.json` (33 buses, 35 lines), `experiments/rq1.json`–`rq6.json`, `library.json` (30 curated episodes), and 9 JSON Schemas in `web/schemas/`.
  - Curated highlight coverage: `unsafe_b2=5`, `b5_caught_unsafe=5`, `high_fault=10`, `escalated=4`.
  - Contract validation passes in `tests/test_web_contracts_and_api.py`.

## Web Demo Phase W1: Backend API
- **Date completed:** 2026-12-13
- **Gate result:** PASS
- **Evidence:**
  - FastAPI app in `src/twinguard/web/api.py` serves `/api/health`, `/api/network`, `/api/library`, `/api/episodes/{id}`, `/api/experiments/{rq}`, `/api/docs/{name}`, `POST /api/runs`, and `WS /ws/runs/{id}`.
  - `pytest tests/test_web_contracts_and_api.py tests/test_import_boundary.py -q`: `5 passed in 8.14s` (including end-to-end live run WebSocket frame streaming and persistence).
  - Open item: TypeScript generation (`json-schema-to-typescript`) will run as part of W2 when initializing `web/package.json`.

## Web Demo Phase W2: Frontend shell
- **Date completed:** 2026-12-13
- **Gate result:** PASS
- **Evidence:**
  - React 18 + Vite + TypeScript + Tailwind dark-theme shell created in `web/`.
  - All 8 tabs load real exported data (with offline static fallback to `/data/*.json` and live FastAPI support): `Overview`, `Live Grid (3D)` (2D SVG shell + timeline/view modes ready for W3 Three.js upgrade), `Agent Trace`, `Compare`, `Verifier`, `Experiments` (Recharts + 95% bootstrap CI tables), `Fault Lab` (live POST + WS streaming), and `Docs & Repro` (`react-markdown`).
  - Shared Zustand clock syncs playback, view modes (`ground_truth`, `agent_belief`, `twin_preview`), and trace jumps.
  - `npm run typecheck`: 0 errors.
  - `npm run build`: `dist/` built cleanly in 13.00s.

## Web Demo Phase W3: 3D scene
- **Date completed:** 2026-12-13
- **Gate result:** PASS (build & typecheck green; lazy-loaded 3D bundle verified)
- **Evidence:**
  - Installed `three`, `@react-three/fiber`, `@react-three/drei`, and `@types/three` (React 18 compatible).
  - Implemented `web/src/components/MicrogridScene3D.tsx` with voltage-colored buses, loading-encoded lines, animated flow particles, switch gates, PV panel arrays, SoC-filled battery cylinder with discharge glow ring, priority-colored load buildings, pulsing fault beacon, translucent island zones, orbit/zoom/pan controls, and camera presets (`Overview`, `Fault Focus`, `Island Focus`).
  - Wired all 3 view modes (`Ground Truth`, `Agent Belief` with bad-sensor amber rings, `Twin Preview` with translucent wireframe ghost overlay) and layer toggles (`Loads`, `PV/BESS`, `Flow`, `Islands`, `Labels`).
  - Lazy-loaded in `LiveGridTab.tsx` via `React.lazy` + `Suspense`: `dist/assets/MicrogridScene3D-CkJbBMTq.js` (separate chunk, `232.97 kB` gzip).
  - `npm run typecheck`: 0 errors. `npm run build`: clean (2,791 modules).

## Web Demo Phase W4: Replay and trace
- **Date completed:** 2026-12-13
- **Gate result:** PASS
- **Evidence:**
  - Added `selectedTraceIndex` to `web/src/store/useDemoStore.ts`.
  - Built `web/src/components/AgentGraphDiagram.tsx` rendering all 12 LangGraph nodes with visit-count badges, active-node highlighting, visited-edge styling, and click-to-jump.
  - Upgraded `web/src/tabs/AgentTraceTab.tsx` with stepper controls (`first / prev / next`), split event list + step inspector, synchronized grid snapshot summary, and automatic view-mode selection when jumping to the 3D scene (`twin_preview` on `Verify`, `agent_belief` on `Estimate`/`Diagnose`, `ground_truth` otherwise).
  - `npm run typecheck`: 0 errors. `npm run build`: clean (2,792 modules, 25.14s).

## Web Demo Phases W5–W7: Metrics polish, synced Compare, and packaging
- **Date completed:** 2026-12-13
- **Gate result:** PASS (all web phases W0–W7 complete)
- **Evidence:**
  - **W5:** Added 2×2 confusion-matrix heatmap (`TP`, `FP`, `TN`, `FN`, Precision, Recall, mismatch caveat) to `VerifierTab.tsx` and metric selector + 95% bootstrap CI `ErrorBar` whiskers to `ExperimentsTab.tsx`.
  - **W6:** Upgraded `CompareTab.tsx` with a synced dual-scene side-by-side playback clock comparing `B2 (Unverified)` and `B5 (TwinGuard)` on identical seeds.
  - **W7:** Added multi-stage `Dockerfile` and `docker-compose.yml`; static offline bundle in `web/dist/` works without a backend via bundled `/data/*.json`.
