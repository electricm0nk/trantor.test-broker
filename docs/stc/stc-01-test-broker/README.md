---
title: STC-01 — Test machine broker — Package
status: running (unattended, provisional decisions)
bundle_id: STC-01
slug: test-broker
scope: docs/stc/stc-01-test-broker
artifact_type: release-index
canonical_branch: stc-01-test-broker
board: YouTrack TB, board "test-broker STC-01", Epic TB-15
target_version: 0.1.<release run number> (first value fixed by E4.4)
canonical_source: docs/stc/stc-01-test-broker (this folder)
date: 2026-12-11
---

# STC-01 — Test machine broker — Package

> ## ⚠️ OPERATING METHOD — REQUIRED FOR THIS BUNDLE ⚠️
>
> Operated by scripted dispatch from a live Claude Code session (`Workflow` tool), not a timer loop. The per-cycle
> procedure, audits, YouTrack moves and closure are in [`workflow-instruction.md`](./workflow-instruction.md); the
> *what* is [`scope-draft.md`](./scope-draft.md). **Unattended mode** from 2026-12-11 (`decisions.md` D-6).

## 0. Preamble

Builds `docs/design.md`: a lab-wide lease broker over fast `terminus` slots, elastic Proxmox VMs and temporary hosts,
with a per-project test image library, the codex cut-over, the stepwise Hermes shrink and an experiment review.

## 1. Bundle snapshot

| Field | Value |
|---|---|
| Bundle ID | `STC-01` |
| Slug | `test-broker` |
| Canonical branch | `stc-01-test-broker` (2026-12-11) |
| Board | YouTrack `TB`, board `test-broker STC-01`; Epic TB-15; work cards TB-16..TB-51 (2026-12-11) |
| Intake | tag `test-broker-intake`: TB-1..TB-14 (TB-2..TB-14 closed into work cards; TB-1 open, `needs-todd`) |
| Epics / criteria | 12 / 36 (14 with an owner step, 4 with a date gate) |
| Target version | `0.1.<release run number>`; first value recorded by E4.4 |
| Dispatch mechanism | scripted dispatch from a live session, `workflow-instruction.md` §2 |
| Cadence | none; live session |
| Closure gate | every card under TB-15 `Done`; retrospective written and cited; sweep; `stc-01-test-broker` → `main` (pre-approved); release notes (`workflow-instruction.md` §11) |

## 2. Files in this folder

| File | Job |
|---|---|
| [`scope-draft.md`](./scope-draft.md) | intent, intake mapping, epics and criteria, order, questions |
| [`decisions.md`](./decisions.md) | D-0..D-10 (provisional picks, unattended mode, pre-approved merges, Vault rule) and owner-only actions |
| [`forward-scope-register.md`](./forward-scope-register.md) | committed, implied, candidate and excluded scope |
| [`technical-design.md`](./technical-design.md) | repo layout, agent and broker APIs, state machine, providers, config schemas |
| [`technical-requirements.md`](./technical-requirements.md) | prerequisites, R1–R9, out of scope |
| [`epic-breakdown.md`](./epic-breakdown.md) | parallel/serial map with card ids, partitions, criteria |
| [`risks-and-open-questions.md`](./risks-and-open-questions.md) | self-healable vs not, open questions, partitions |
| [`acceptance-and-verification.md`](./acceptance-and-verification.md) | closure gates and per-criterion verification |
| [`content-unit-inventory.md`](./content-unit-inventory.md) | criteria counts, components, experiment baseline |
| [`workflow-instruction.md`](./workflow-instruction.md) | pre-launch checks (run), dispatch, per-cycle procedure, receipt, closure |
| [`progress.md`](./progress.md) | live status matrix and cycle log |
| [`release-notes.md`](./release-notes.md) | generated at closure |
| [`artifacts/README.md`](./artifacts/README.md) | cycle receipts per epic |
| [`references/README.md`](./references/README.md) | doctrine, tools, lab docs, YouTrack |

## 3. In-repo cross-references

- Design: `../../design.md`. Agent rules: `../../../AGENTS.md`. Doctrine: `../../conduct/`.
- Tools: `../../../tools/retro.py`, `../../../tools/yt-card.sh`. Owner scripts: `../../../ops/owner/`.

## 4. Relationship to other bundles

First bundle of this repo. Codex runs its own STC bundles; this bundle's codex changes are PRs into codex `develop`
limited to the files in `risks-and-open-questions.md`.

## 5. Build version target

`0.1.<GitHub Actions run number of the release workflow>` for broker and agent images (D-5). No run exists at
authoring; E4.4 records the first value.

## 6. Closure obligation

The closure epilogue (E12.1) follows `workflow-instruction.md` §11: final scan with no open card under TB-15;
retrospective cited from `references/README.md`; sweep; lab docs done by E11.1 count as this bundle's architecture-docs
refresh; merge into `main`; release notes. A filed blocker never satisfies the scan.

## 7. Package construction

Authored in-repo on 2026-12-11 from the chassis templates (`stc-bundle-authoring` 1.6.0). All 13 chassis files and
`artifacts/epic_1..12/` exist. Placeholders remaining are schema templates and builder-filled values (§9 of the
workflow instruction).
