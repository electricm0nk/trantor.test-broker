---
title: STC-01 — Decisions
bundle_id: STC-01
artifact_type: decisions
date: 2026-12-11
---

# STC-01 — Decisions

Numbering: `D-<n>` for bundle-wide decisions; a cycle that decides something adds `D-<epic>.<cycle>-<n>` below.
**Provisional** means taken by default-and-flag while the owner is away (D-6). The owner overturns one by commenting on
YouTrack TB-1; the orchestrator then re-plans the cycles named in that decision.

## Bundle-wide

**D-0 Design decisions already made by the owner (2026-12-10, firm).** The broker runs on k3s. `terminus` stays walled
off and is reached only through `lab-test-agent`. 3 `terminus` slots of 4 vCPU / 16 GiB, any image, guests yield to the
owner. `fourdogs` = `fourdogs-central`, `fourdogs-central-ui`, `central-mcp-server`. Code lives in `trantor.test-broker`;
`terminus.infra` keeps the guests and installs the agent.

**D-1 TB-1 items (provisional).** Items 1, 2, 3, 5, 7 and 8 of design §9 are taken as designed: the agent as in §4.1;
90 s heartbeat and caps of 1.5 × p99 learned daily; the broker makes all resets and holds the agent and Proxmox tokens;
the Hermes shrink steps of §7; each project's repo owns its `test-image/`, `codex` first; temporary hosts join outbound
with a per-host token, fence self-check, drain. Item 4: elastic budget 4 VMs × 4 vCPU / 16 GiB, fenced by **Proxmox
per-VM firewall on `vmbr0`** (security group `test-fence`, created by `ops/owner/proxmox-test-pool.sh`), not a separate
bridge or VLAN, because it needs no switch change and is proven from inside a VM (E6.1). Affects E6, E7.1.

**D-2 Calendar scope stays in STC-01 (provisional).** E5.2, E10 and E11.2 stay in the bundle behind date gates; the
bundle runs about 8–10 weeks. Alternative not taken: close after E9 and E11.1 and move E10 and E11.2 to STC-02. A
date gate not yet reached is not a blocker and does not pause the bundle.

**D-3 Blank slot = reset with `{"image": null}` (provisional).** The agent keeps four calls; a reset with a null image
powers the guest off and leaves its overlay unused. Affects E2.2, E4.3.

**D-4 Merges outside this repo (provisional).** The owner merges every PR in `terminus.infra` (production `terminus`
and k3s desired state) and `codex` (its own tranche flow). `tripbinder` and `fourdogs` `test-image/` changes also go as
PRs the owner merges. **Open to the owner:** should those two projects take the change through their own agents or STC
flows instead? Until answered, E8.2 and E8.3 open PRs and wait.

**D-5 Versions (provisional).** Broker and agent images are `0.1.<GitHub Actions run number>`; library images are
`<project>-<date>-<sha>.qcow2`. The repo has no other version source. Recorded in `workflow-instruction.md` §8.

**D-6 Unattended mode (owner directive 2026-12-11, firm).** *"I'd like to get as much done without me up front. I'm
getting ready to leave for the weekend and probably won't be able to do much, but do want you to keep moving this
project forward."* The five-rule protocol applies (chassis `references/unattended-mode-doctrine.md`):
1. Default-and-flag, not ask: pick the safer default, record it in `progress.md`, continue.
2. No clarifying questions to the owner during dispatch.
3. Blockers are recorded, not raised: command and exit code in `progress.md` and on the card; the orchestrator moves to
   the next ready card.
4. `decision-blocked` is allowed: record the reason, take the safe default, carry on with independent cards.
5. Closure is a goal, not a stop signal.
Mirrored in `workflow-instruction.md` (UNATTENDED MODE callout) and `progress.md` (cycle 0).

**D-7 Merges into this repo are pre-approved (owner, 2026-12-11, firm).** *"I can preapprove you to do any an all merges
into the new repo."* Cycles merge their own branches into `stc-01-test-broker`; closure (E12.1) merges
`stc-01-test-broker` into `main` without a further owner gate.

**D-8 Hermes resize not before about 2026-12-18 (owner, 2026-12-11, firm).** It needs a reboot. E10.2 and E10.3 cannot
start before then whatever the data says.

**D-9 Vault access (firm, from trantor.lab `docs/runbooks/agent-vault-access.md`).** Agents use only the Hermes AppRole
(`~/.hermes/vault-approle.env` on Hermes), run Vault and YouTrack calls on Hermes, and never use the root token present
in the owner's desktop shell. The AppRole can read and write `hermes/test-broker/*` and `hermes/youtrack/cloud`
(checked 2026-12-11). The owner creates the broker tokens with `ops/owner/vault-test-broker-tokens.sh` and the Proxmox
token with `ops/owner/proxmox-test-pool.sh`; an agent write there was refused by the session's permission check.

**D-10 Tests of this repo run locally (firm).** This repo's suites are pure Python and run on the dispatching box. Live
proofs run from Hermes, the box the `terminus` guests already accept. Codex's own test lanes are not used by this bundle.

**D-11 Agents merge their own `terminus.infra` PRs and deploy (owner, 2026-12-11: "merge it", "and deploy").** For
STC-01 cycles only (E2.3, E3.1, E4.4, E10.1's alert rule), the cycle that opened a `terminus.infra` PR merges it and
runs the deploy itself: `Deploy terminus KVM host` for `terminus` changes, the Temporal `ReleaseWorkflow` / Argo path
for k3s changes. Supersedes D-4 for `terminus.infra` only; `codex`, `tripbinder` and `fourdogs` PRs still wait for the
owner. Guardrails, each a check with a nonzero exit, not a promise:
- the PR's checks are green and its diff touches only the files the cycle's row lists;
- before a `terminus` deploy, no codex lock is held on Hermes (`~/.local/state/codex-run-tests/locks` empty) and no
  run is under way on `test-01`/`test-02`; otherwise wait inside the turn (poll every 5 min, up to 60 min), then
  report `partial`;
- never pass `-e reset_guests`, never change the owner's guest size limit beyond what E3.1 states, never touch
  Proxmox or the datacenter firewall;
- after the deploy, the cycle verifies the guests answer SSH from Hermes and records it in the receipt; a failed
  deploy is reverted by a revert PR, merged and deployed the same way, and the card is tagged `needs-todd`.

D-11 amendments (orchestrator, 2026-12-11):
- **Merge path.** The session's permission check refused a cycle agent's `gh pr merge` in `terminus.infra` (E2.3, PR
  373) while it allowed another (E4.4, PR 372). A cycle therefore stops at "PR open, checks green, guardrails
  passed" and returns the PR URL; the orchestrator re-checks the guardrails, reviews the diff and merges. PR 373 was
  merged this way (`e8aeb9b39d`); its deploy, run `48819426997`, succeeded with guests untouched.
- **E4.4 scope** includes the release plumbing `ReleaseWorkflow` needs in `terminus.infra`: the two Semaphore project 3
  templates (`seed-test-broker-secrets`, `verify-test-broker-deploy`), their playbooks and tofu entries, and a verifier
  Role in namespace `test-broker`.

## Owner-only actions (the orchestrator prepares, the owner does)

| Action | Cycle | Status 2026-12-11 |
|---|---|---|
| Run `ops/owner/proxmox-test-pool.sh` (pool, token, `test-fence`) | E6.1 | done 2026-12-11; datacenter firewall reported disabled |
| Run `ops/owner/vault-test-broker-tokens.sh` | E2.3, E4.4 | done 2026-12-11; `agent`, `clients`, `proxmox` present (AppRole read, field names) |
| Enable the datacenter firewall with rules that keep host access | E6.1 | waits for the prepared rule set |
| Merge `terminus.infra` PRs and run `Deploy terminus KVM host` | E2.3, E3.1, E4.4, E10.1 | delegated to the cycles (D-11) |
| Merge `codex` PRs into `develop` | E5.1, E5.3, E7.2, E10.1 | — |
| Merge `tripbinder` and `fourdogs` PRs (or answer D-4) | E8.2, E8.3 | — |
| Delete the Semaphore reset templates and `hermes/terminus/semaphore/guest-reset` | E5.4 | — |
| Resize Hermes (reboot) | E10.2, E10.3 | not before about 2026-12-18 |
| Provide and name a laptop | E9.3 | — |

## Cycle decisions

(Added by cycles as `D-<epic>.<cycle>-<n>`.)

**D-1.1-1 HTTP framework (provisional, E1.1).** Broker and agent use the standard library `http.server`
(`ThreadingHTTPServer`), as `technical-design.md` prefers; the only runtime dependency is `pyyaml` (config files).
Revisit only if a test in E2.1 or E4.2 shows it insufficient.

**D-2.3-1 Agent metrics and code delivery (provisional, E2.3).** Prometheus scrapes `terminus` (node exporter, `10.0.0.8:9100`); the agent's `/metrics` reach it through the node exporter textfile directory so the agent token stays on `terminus`. The agent code is delivered as a copy inside the `terminus.infra` role (this repo is private; source commit recorded in `files/agent/SOURCE`). Alternative not taken: a Prometheus scrape with a bearer token from an ExternalSecret (a missing secret would stop the cluster's Prometheus). Affects E3.1, E4.4, E10.1.
