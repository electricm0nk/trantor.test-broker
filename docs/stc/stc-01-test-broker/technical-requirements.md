---
title: STC-01 — Technical requirements
bundle_id: STC-01
artifact_type: technical-requirements
date: 2026-12-11
---

# STC-01 — Technical requirements

## Prerequisites (checked in `workflow-instruction.md` §1 with real output)

1. Repo `electricm0nk/trantor.test-broker` with branch `stc-01-test-broker` pushed.
2. YouTrack project `TB` reachable from Hermes; Epic TB-15 and work cards TB-16 to TB-51 exist; board `test-broker STC-01`.
3. Hermes AppRole can read `hermes/youtrack/cloud` and `hermes/test-broker/*` (presence checked without printing).
4. `tools/retro.py` runs; `docs/conduct/blocker-doctrine.md` and `deferral-doctrine.md` exist.
5. Python 3.12 and `git` on the dispatching box; `gh` logged in with push rights to this repo.
6. Per-cycle prerequisites (owner scripts, merged PRs, dates) are in `epic-breakdown.md` and checked at dispatch.

## Normative requirements

- **R1 `terminus` stays walled off.** Nothing in this bundle grants SSH, sudo or libvirt rights on `terminus` to the
  broker or any service. The agent runs as `vm-runner`, runs no caller command, and opens one ufw port to the k3s node
  source addresses only.
- **R2 No secrets anywhere they can leak.** No token, webhook address or Semaphore task object in code, config, logs,
  receipts, cards or images. Tokens come from Vault through ExternalSecrets (k3s) or from Vault at start (agent). The
  builder refuses to publish an image with keys, tokens or `.env` files.
- **R3 Down means local.** Every client falls back to a local run when the broker does not answer within 5 s. Codex
  keeps its 3-cargo guard until E10.1 tightens it.
- **R4 Fencing.** A call on an ended lease returns 410 and changes nothing.
- **R5 Test machines are disposable and fenced.** No lab credentials on a test machine; no route to LAN, tailnet or
  link-local from a test VM (E6.1 proves it from inside one).
- **R6 Release path.** The broker deploys through trantor.lab's lab-built path (Actions → GHCR → `terminus.infra` →
  Temporal `ReleaseWorkflow` → Argo). No kubectl, kubeconfig or helm from a cycle.
- **R7 No stubs in shipping code.** Fakes for libvirt, the agent and the Proxmox API live under `tests/` only.
- **R8 Measured, not estimated.** Clone time, reset time, slot memory and speed figures are reported with the command
  that produced them and their denominator.
- **R9 Owner changes go through the owner.** Guest sizes, new images, Proxmox rights, Hermes size, Semaphore and Vault
  deletions are prepared by a cycle and done by the owner (`decisions.md`, owner-only actions).

## Out of scope

The burst tier; closing a pool's internet egress; per-stage `verify.sh` leases as a deliverable; renaming the
`terminus.*` repos; a `terminus` reboot test; Prometheus retention changes.
