# Hand-Checked Microgrid Topologies (Phase 1)

These 12 topologies (including 3 islanded cases: `T02`, `T08`, `T09`) are verified in `tests/test_topologies.py` against `PandapowerBackend`.

| ID | Network | Open switches | Close switches | Radial | Energized islands | Unsupplied loads | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| T01 | `minimal_island` | none | none | Yes | 1 | No | Connected baseline |
| T02 | `minimal_island` | `sw_main` | none | Yes | 2 | No | **Islanded** PV + load + GFM battery slack |
| T03 | `minimal_island` | `sw_load` | none | Yes | 1 | Yes | Load isolated from supply |
| T04 | `ieee33_der` | none | none | Yes | 1 | No | Base 33-bus radial feeder with 3 PVs + BESS |
| T05 | `ieee33_der` | `sw_line_5` | `sw_tie_1` | Yes | 1 | No | Radial reconfiguration via tie 1 |
| T06 | `ieee33_der` | `sw_line_10` | `sw_tie_2` | Yes | 1 | No | Radial reconfiguration via tie 2 |
| T07 | `ieee33_der` | `sw_line_28` | `sw_tie_3` | Yes | 1 | No | Radial reconfiguration via tie 3 |
| T08 | `ieee33_der` | `sw_line_10` | none | Yes | 2 | No | **Islanded** downstream section powered by `bess_1` + `pv_1` |
| T09 | `ieee33_der` | `sw_main` | none | Yes | 2 | No | **Islanded** full feeder after loss of main grid |
| T10 | `ieee33_der` | `sw_line_22` | none | Yes | 1 | Yes | Lateral branch disconnected (dead island) |
| T11 | `ieee33_der` | none | `sw_tie_1` | No | 1 | No | Intentional closed loop (triggers `loop_closed`) |
| T12 | `ieee33_der` | `sw_line_5`, `sw_line_28` | `sw_tie_1`, `sw_tie_3` | Yes | 1 | No | Double radial reconfiguration |
