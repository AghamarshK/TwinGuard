# TwinGuard

A verify-before-execute recovery agent for renewable microgrid fault response (**simulation only**).

Hackathon track: Recovery-Aware Agents for Renewable Microgrid Fault Response  
SDGs: SDG 7 (Affordable and Clean Energy) and SDG 9 (Industry, Innovation and Infrastructure)

> Note: The plant simulation is quasi-static (SimPy events + power flow after each event). Electromagnetic and electromechanical transients are not modeled, and results do not claim hardware validity.

## Status

| Phase | Scope | Status |
| --- | --- | --- |
| 0 | Foundations and schemas | Gate passed (2026-12-12) |
| 1 | Microgrid model and power flow | Gate passed (2026-12-12) |
| 2 | Plant simulation and fault library | Gate passed (2026-12-12) |
| 3 | Unreliable telemetry and tools | Gate passed (2026-12-12) |
| 4 | Estimation, conflicts, diagnosis | Gate passed (2026-12-12) |
| 5 | Digital twin and verifier | Gate passed (2026-12-12) |
| 6 | Agent graph, checkpoints, escalation | Gate passed (2026-12-12) |
| 7 | Baselines and evaluation harness | Gate passed (2026-12-12) |
| 8 | Experiments, analysis, release | Gate passed (2026-12-12) |

## Quick start (Phase 0)

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.lock
pip install -e . --no-deps
pytest -q
ruff check src tests
ruff format --check src tests
```

## Reference documents

- [README.pdf](README.pdf) — full project overview, architecture, definitions, and metrics
- [IMPLEMENTATION_SCHEDULE.pdf](IMPLEMENTATION_SCHEDULE.pdf) — phases, gates, timeline, and risk register
- [AI_BUILDER_GUIDE.pdf](AI_BUILDER_GUIDE.pdf) — non-negotiable rules, interfaces, schemas, and phase task specs
- [docs/PHASE_LOG.md](docs/PHASE_LOG.md) — completed phase reports and gate evidence
- [docs/DECISIONS.md](docs/DECISIONS.md) — recorded design and environment decisions
