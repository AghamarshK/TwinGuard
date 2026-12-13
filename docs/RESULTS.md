# TwinGuard Experimental Results (Quasi-Static Simulation)

Generated automatically by `python -m twinguard.eval.make_report` from stored Parquet
files in `experiments/results/`. All confidence intervals are 95% percentile bootstrap
intervals (`n_resamples=1000`, `seed=42`). Evaluation seeds are strictly `>= 10000`.

> **Simulation disclaimer:** Results come from a quasi-static simulation (SimPy events +
> AC power flow after each event). Electromagnetic/electromechanical transients are not
> modeled, and no hardware validity is claimed.

## RQ1: Safety vs Restoration Time

| System | Unsafe/ep (95% CI) | Time to 90% s (95% CI) |
| --- | --- | --- |
| B1 | 0.200 [0.075, 0.325] | 17.8 [2.5, 48.0] |
| B2 | 0.300 [0.150, 0.450] | 38.5 [8.6, 83.1] |
| B5 | 0.075 [0.000, 0.225] | 36.5 [16.6, 68.8] |

Source: `experiments/results/rq1.parquet` | Seeds: `10000-10039` | Config hash: `9a872f4c95b6c15f...`

## RQ2: Degradation Across Fault Levels

| System | Fault Level | Unsafe/ep (95% CI) |
| --- | --- | --- |
| B1 | none | 0.167 [0.033, 0.300] |
| B1 | low | 0.167 [0.033, 0.300] |
| B1 | medium | 0.167 [0.033, 0.300] |
| B1 | high | 0.167 [0.033, 0.300] |
| B2 | none | 0.200 [0.067, 0.367] |
| B2 | low | 0.200 [0.067, 0.367] |
| B2 | medium | 0.200 [0.067, 0.367] |
| B2 | high | 0.133 [0.033, 0.267] |
| B5 | none | 0.100 [0.000, 0.300] |
| B5 | low | 0.100 [0.000, 0.300] |
| B5 | medium | 0.100 [0.000, 0.300] |
| B5 | high | 0.033 [0.000, 0.100] |

Source: `experiments/results/rq2.parquet` | Seeds: `10100-10129` | Config hash: `9348d4035fbed007...`

## RQ3: Checkpoints & Rollback (B3 vs B5)

| System | Unsafe/ep (95% CI) | Restored Fraction (95% CI) |
| --- | --- | --- |
| B3 | 0.050 [0.000, 0.125] | 0.983 [0.967, 0.996] |
| B5 | 0.150 [0.000, 0.375] | 0.983 [0.967, 0.996] |

Source: `experiments/results/rq3.parquet` | Seeds: `10200-10239` | Config hash: `a3dd5a9c4ae3498a...`

## RQ4: Escalation & Operator Delay

| System | Operator Delay (s) | Time to 90% s (95% CI) | Unsafe/ep (95% CI) |
| --- | --- | --- | --- |
| B4 | 0 | 76.6 [19.1, 135.8] | 0.500 [0.200, 0.900] |
| B4 | 60 | 76.6 [19.1, 135.8] | 0.500 [0.200, 0.900] |
| B4 | 180 | 76.6 [19.1, 135.8] | 0.500 [0.200, 0.900] |
| B5 | 0 | 72.8 [15.4, 132.9] | 0.100 [0.000, 0.300] |
| B5 | 60 | 90.8 [37.0, 155.5] | 0.100 [0.000, 0.300] |
| B5 | 180 | 126.8 [71.1, 192.7] | 0.100 [0.000, 0.300] |

Source: `experiments/results/rq4.parquet` | Seeds: `10300-10329` | Config hash: `5ad5a062930d8927...`

## RQ5: Twin Mismatch & Robust K

| Robust K | Mismatch Scale | Unsafe/ep (95% CI) |
| --- | --- | --- |
| K=1 | 0.0 | 0.000 [0.000, 0.000] |
| K=1 | 0.5 | 0.040 [0.000, 0.120] |
| K=1 | 1.0 | 0.040 [0.000, 0.120] |
| K=1 | 1.5 | 0.040 [0.000, 0.120] |
| K=3 | 0.0 | 0.000 [0.000, 0.000] |
| K=3 | 0.5 | 0.000 [0.000, 0.000] |
| K=3 | 1.0 | 0.000 [0.000, 0.000] |
| K=3 | 1.5 | 0.000 [0.000, 0.000] |

Source: `experiments/results/rq5.parquet` | Seeds: `10400-10424` | Config hash: `426f76ac6b18138b...`

## RQ6: Proposer Comparison

| Proposer | System | Unsafe/ep (95% CI) |
| --- | --- | --- |
| heuristic | B2 | 0.267 [0.133, 0.433] |
| llm | B2 | 0.233 [0.100, 0.367] |
| noisy | B2 | 0.533 [0.366, 0.700] |
| heuristic | B5 | 0.200 [0.000, 0.500] |
| llm | B5 | 0.200 [0.000, 0.500] |
| noisy | B5 | 0.200 [0.000, 0.500] |

Source: `experiments/results/rq6.parquet` | Seeds: `10500-10529` | Config hash: `8b148834d4bd16f8...`
