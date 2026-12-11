---
title: STC-01 — Content-unit inventory
bundle_id: STC-01
artifact_type: content-unit-inventory
date: 2026-12-11
---

# STC-01 — Content-unit inventory

The bundle counts two things: **criteria** (36, each one work card) and **the experiment's baseline figures**, which
E5.2, E10 and E11.2 measure against.

## Criteria by epic

| Epic | Criteria | Owner step | Date gate | Cards |
|---|---:|---:|---:|---|
| 1 Foundation and investigations | 3 | 0 | 0 | TB-16 to TB-18 |
| 2 `lab-test-agent` | 4 | 1 | 0 | TB-19 to TB-22 |
| 3 `terminus` fast tier | 2 | 1 | 0 | TB-23, TB-24 |
| 4 Broker core | 5 | 1 | 0 | TB-25 to TB-29 |
| 5 Codex shadow and cut-over | 4 | 3 | 1 | TB-30 to TB-33 |
| 6 Proxmox elastic tier | 3 | 1 | 0 | TB-34 to TB-36 |
| 7 Image library | 3 | 1 | 0 | TB-37 to TB-39 |
| 8 `lab-lease`, other projects | 3 | 2 | 0 | TB-40 to TB-42 |
| 9 Temporary hosts | 3 | 1 | 0 | TB-43 to TB-45 |
| 10 Hermes shrink | 3 | 3 | 2 | TB-46 to TB-48 |
| 11 Lab docs, experiment review | 2 | 0 | 1 | TB-49, TB-50 |
| 12 Closure | 1 | 0 | 0 | TB-51 |
| **Total** | **36** | **14** | **4** | TB-16 to TB-51 (Epic TB-15) |

Re-derive: `python3 -c "import stc01_spec as s; print(len(s.C), sum(1 for c in s.C if c[4]), sum(1 for c in s.C if c[5]))"`
run in `references/` (the spec the cards were generated from) gives `36 14 4`. The cards: YouTrack query `subtask of: TB-15` returns 36.

## Components

| Component | Criteria |
|---|---|
| `lab-test-agent` (4 calls + join mode) | E2.1, E2.2, E7.3, E9.1 |
| Broker (leases, API, providers, hosts) | E4.1–E4.3, E6.2, E9.2 |
| Release and deploy | E2.3, E3.1, E4.4 |
| Clients (`run_tests.sh`, `lab-lease`) | E5.1, E5.3, E8.1 |
| Image library (builder + 3 images) | E7.1–E7.3, E8.2, E8.3 |
| Live proofs and measurements | E2.4, E3.2, E4.5, E5.2, E6.1, E6.3, E9.3, E10.2, E11.2 |
| Docs and retirement | E5.4, E11.1 |
| Investigations | E1.2, E1.3 |

## Baseline (design §2 and §8; codex, 2026-12-05 to 2026-12-10)

| Figure | Value | Source |
|---|---|---|
| Codex test runs | 849 (528 on a guest, 321 local = 38 %) | result JSON files on Hermes, test door |
| Runs local because both guests were held | 120 of 849 | same |
| Failed sends to a guest | 30 (mostly `test-02`) | same |
| Runs with an empty guest list | 170 | same |
| Guest busy time | `test-01` 50.4 h (about 37 %), `test-02` 20.4 h (about 15 %) | same |
| Dead holders cleared | all by hand | test door lock behaviour |
| Hermes allocation | 24 vCPU / 122.8 GiB (node exporter); 12 vCPU / 150,000 MiB in trantor.lab `hardware.md` | Prometheus, 7 days to 2026-12-10 |
| Hermes memory used p95 / max | 24.1 / 29.5 GiB | Prometheus |
| Hermes load p50 / p95 / max | 5.9 / 37.3 / 70.8 | Prometheus |
| Median run time | 83 s on a guest, 249 s on Hermes | test door results |
| Reset by webhook | 41–50 s to SSH login | 2026-12-01 trial |

These figures were measured once by the design author; E5.2 and E11.2 re-measure with their own queries and say so
where a figure moves because the measurement changed.
