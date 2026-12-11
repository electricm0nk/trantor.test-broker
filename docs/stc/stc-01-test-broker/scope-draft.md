---
title: STC-01 — Test machine broker — Scope draft
status: signed off provisionally 2026-12-11 (owner away; picks are default-and-flag, see decisions.md)
bundle_id: STC-01
slug: test-broker
artifact_type: scope-draft
canonical_branch: stc-01-test-broker
date: 2026-12-11
---

# STC-01 — Test machine broker — Scope draft

**Signed off provisionally on 2026-12-11.** The owner left for the weekend and asked for as much progress as possible
without them. The §6 picks are taken as default-and-flag decisions (`decisions.md` D-1 to D-5) and the bundle runs in
unattended mode (D-6). The owner can overturn any pick on YouTrack TB-1; the affected cycles are then re-planned.

## 1. Intent

Build the design in [`docs/design.md`](../../design.md): one lab-wide broker that hands out test machines from
three tiers by short leases, a narrow agent on `terminus`, a library of per-project test images, an elastic
Proxmox tier, temporary hosts, and the stepwise Hermes shrink, then judge it as an experiment (design §8).

**Definition of done.** Every criterion in §3 is `complete`. That includes the experiment review (E11.2),
which gives the owner a keep, change or remove recommendation backed by numbers.

## 2. Intake

Intake is every YouTrack card tagged `test-broker-intake` in project `TB`, read on 2026-12-11: TB-1 to TB-14,
all `Submitted`, no comments. The tag is re-read when the package is built; a card the owner adds or removes
by tag before then changes the scope.

| Intake card | Served by |
|---|---|
| TB-1 Owner decisions | launch gate (§6), not a cycle |
| TB-2 `lab-test-agent` | E2 |
| TB-3 `terminus` 3 slots | E3 |
| TB-4 Broker core | E4 |
| TB-5 Shadow week | E5.1, E5.2 |
| TB-6 Codex cut-over | E5.3, E5.4 |
| TB-7 Image library, `codex` image | E7 |
| TB-8 Proxmox elastic tier | E6 |
| TB-9 `lab-lease`, `tripbinder` and `fourdogs` images | E8 |
| TB-10 Temporary hosts | E9 |
| TB-11 Shrink Hermes | E10 |
| TB-12 Failed sends, guest disk | E1.2 |
| TB-13 Empty guest list bypass | E1.3 |
| TB-14 Experiment review, lab docs | E11 |

Package build (2026-12-11) re-read the tag (same 14 cards), created Epic TB-15 with work cards TB-16 to TB-51, and
closed TB-2 to TB-14 with a comment naming their work cards. TB-1 stays open with `needs-todd`.

## 3. Epics and criteria

Each criterion is one cycle and one YouTrack work card. **Owner step** marks a criterion that cannot finish
without the owner (a merge into another repo, a production deploy, a credential, a resize, a laptop). The
cycle prepares the change completely, comments it on its card with tag `needs-todd`, and finishes once the
owner has acted. **Date gate** marks a criterion that may not start before measured data exists. A date gate
not yet reached is not a blocker; the cycle is simply not dispatched.

**E1 — Foundation and investigations**
- 1.1 Repo skeleton: Python 3.12 package layout (`broker/`, `agent/`, `lease/`, `builder/`, `config/`),
  pytest, ruff, GitHub Actions CI on hosted runners, `tools/retro.py`, `config/pools.yml` and
  `config/machines.yml` with a schema check.
- 1.2 Investigate the 30 failed sends (mostly `test-02`) and guest disk use (TB-12). Read-only. Findings
  feed the health checks in E4.3.
- 1.3 Investigate the 170 codex runs with an empty guest list (TB-13). Read-only. Findings feed E5.3 and E10.1.

**E2 — `lab-test-agent` on `terminus`**
- 2.1 Agent: `GET /guests`, health, `GET /metrics`, bearer token.
- 2.2 Agent: `POST /guests/<slot>/reset {image}`, `GET /jobs/<id>`, refusal while the deploy lock is held
  or a reset runs, images only from the local approved list.
- 2.3 `terminus.infra` change (owner step): install the agent as `vm-runner`, the deploy `flock` in
  `provision-guests.yml`, one ufw port for the k3s node addresses, node exporter and Prometheus scrape of
  `terminus`, the agent token's Vault path.
- 2.4 Live proof: an agent reset gives a new SSH host key and a clean disk; a reset is refused during a
  deploy; reset time measured against the 41–50 s webhook path.

**E3 — `terminus` fast tier**
- 3.1 `terminus.infra` change (owner step): third slot `test-03`, guest limit 12 vCPU / 48 GiB, slots start
  blank. The `terminus` runbook in `trantor.lab` is updated.
- 3.2 Live proof: three slots, each booted with a named image through the agent; a blank slot holds no memory.

**E4 — Broker core on k3s**
- 4.1 Lease store and state machine (SQLite): heartbeat expiry, fencing (410), caps from design §4.4,
  warning at 80 %, one extension, daily p99 learning.
- 4.2 HTTP API, per-project tokens and pool allow-lists, `/status`, `/metrics`, recovery after restart.
- 4.3 Provider interface, the `terminus` provider, health loop, quarantine and reset orders, routing,
  idle shut-off of fast slots.
- 4.4 Release path (owner step): image to GHCR by Actions, manifests and Argo app in `terminus.infra`,
  Temporal `ReleaseWorkflow`, ExternalSecrets, alert rules to YouTrack.
- 4.5 Deployed smoke test from Hermes: lease, heartbeat, expiry and fencing against live slots.

**E5 — Codex shadow week and cut-over**
- 5.1 Codex change (owner merges): `run_tests.sh` asks the broker and logs the answer, but keeps its locks.
- 5.2 Shadow report (date gate: 7 days of shadow data): broker answers against what the locks did.
- 5.3 Codex change (owner merges): `run_tests.sh` uses leases; broker down within 5 s means local.
- 5.4 Retire the Semaphore reset templates and the webhook secret (owner step: revoking a shared credential
  is the owner's); runbooks updated.

**E6 — Proxmox elastic tier**
- 6.1 Fence, resource pool `test`, broker API token, `cpuunits` (owner step), then proof from inside a VM.
- 6.2 Proxmox provider: clone, start, health, destroy, budget, idle destroy, `min_warm`, orphan cleanup.
- 6.3 Live: elastic `codex` clones; clone time and first-run time measured against the fast tier.

**E7 — Test image library and the `codex` image**
- 7.1 Builder, run by Semaphore: fenced throwaway build VM, base script, project tools script at a pinned
  commit, warm-up, flatten, secret scan, upload to `vm-images` with sha256 in git, smoke run, keep last good.
- 7.2 Codex `test-image/` folder (owner merges).
- 7.3 Publish the `codex` image; the agent fetches and checks images; Proxmox template import; the image
  replaces the gold image on `terminus`.

**E8 — `lab-lease` and other projects**
- 8.1 `lab-lease` single-file client.
- 8.2 `tripbinder` `test-image/` (owner merges), image published, one real run through `lab-lease`.
- 8.3 `fourdogs` `test-image/` in its three repos (owner merges), image published, real runs for API, UI and MCP.

**E9 — Temporary hosts**
- 9.1 Agent join mode: outbound `POST /hosts`, heartbeat, drain, fence self-check.
- 9.2 Broker host registry: approval by name in `machines.yml`, drop after 90 s, speed scoring.
- 9.3 Live trial on a laptop (owner step: the laptop): join, lease, drain, lid closed.

**E10 — Hermes shrink**
- 10.1 Strict local fallback (owner merges): `RUN_TESTS_MAX_CARGO` 1, capped build jobs, 80 % memory
  alert, the bypass closed. Date gate: local fallback under 10 % for 14 days.
- 10.2 Resize Hermes to 12 vCPU / 64 GiB (owner step), then a 14-day watch report.
- 10.3 Resize to 8 vCPU / 48 GiB if the peak stayed under 32 GiB (owner step).

**E11 — Lab docs and experiment review**
- 11.1 Lab docs in `trantor.lab`: broker runbook, `services.md`, `vault-paths.md`, `connection-strings.md`,
  `source-of-truth-map.md`, `hardware.md`.
- 11.2 Experiment review (date gate: 4 weeks after cut-over): design §8's four keep criteria and measured
  items, and a keep, change or remove recommendation.

**E12 — Closure.** Final acceptance scan, retrospective with its YouTrack section, sweep, merge request
`stc-01-test-broker` → `main`, release notes.

Totals: 12 epics, 36 criteria (E1 3, E2 4, E3 2, E4 5, E5 4, E6 3, E7 3, E8 3, E9 3, E10 3, E11 2, E12 1).
Owner steps in 14 criteria; date gates on 4.

## 4. Order

```
E1.1 ─┬─ E2.1 → E2.2 → E2.3* → E2.4 → E3.1* → E3.2
      ├─ E4.1 → E4.2 → E4.3 (after E2.2) → E4.4* → E4.5 (after E2.4) → E5.1* → E5.2⏱ → E5.3* → E5.4*
      ├─ E6.1* → E7.1 → E7.2* → E7.3 → E6.3 (after E6.2, E4.5)
      │          E6.2 (after E4.3)
      ├─ E8.1 (after E4.5) → E8.2*, E8.3* (after E7.1)
      ├─ E9.1, E9.2 (after E4.3) → E9.3*
      └─ E10.1*⏱ (after E5.3, E6.3) → E10.2*⏱ → E10.3*  ·  E11.1 (after E5.4) · E11.2⏱ → E12
E1.2, E1.3: any time, read-only.        * owner step   ⏱ date gate
```

The builder (E7.1) waits for the Proxmox fence (E6.1), because a build VM must be fenced like a test machine.
That order differs from the intake cards' links, which put images straight after the agent.

## 5. Dispatch model

- Scripted dispatch from a live Claude Code session (the `Workflow` tool), per the chassis. No timer loop.
- Models: Sonnet for build and test-first cycles, Opus for adversarial verification and the closure scan,
  Haiku for housekeeping.
- This repo's work lands on `stc-01-test-broker`. Work in another repo (`terminus.infra`, `codex`,
  `tripbinder`, the three `fourdogs` repos, `trantor.lab`) goes as a pull request on a branch
  `tb-stc01-<cycle>`; the owner merges it. `trantor.lab` docs follow that repo's direct-to-`main` rule.
- Cards: YouTrack project `TB`, one `Epic` card for the bundle, one `Task` per criterion, board
  `test-broker STC-01`, per the chassis "Card system — YouTrack".
- Tests of this repo run locally on the dispatching box. Live proofs run from Hermes, the box the
  `terminus` guests already accept.

## 6. Questions for sign-off (answered provisionally: `decisions.md` D-1 to D-5)

1. **TB-1 decisions.** The package assumes the design's proposals for TB-1 items 1, 2, 3, 5, 7 and 8. Item 4
   needs an answer: fence the elastic tier by **(a)** Proxmox firewall rules per VM on `vmbr0`, or
   **(b)** a separate bridge or VLAN? Pick: (a), because it needs no switch change and can be proven from
   inside a VM. Say if any other item should change.
2. **Calendar scope.** E5.2, E10 and E11.2 wait on real time. All of them stay in, the bundle runs about
   8–10 weeks, and date gates hold the waiting cycles back. Or: **(b)** close STC-01 after E9 and E11.1, and
   move E10 and E11.2 to an STC-02 that opens 14 days after cut-over. Pick: (a), the experiment is the point.
3. **Shut-off call.** Idle shut-off needs a way to leave a slot blank. Pick: reset with `{"image": null}`
   powers the guest off and keeps the agent at four calls. The other choice is a fifth call, `POST /guests/<slot>/stop`.
4. **Who merges.** Pull requests in other repos wait for the owner (§5). Pick: yes for `terminus.infra` and
   `codex`. For `tripbinder` and `fourdogs`, should their own agents or STC processes take the `test-image/`
   change instead?
5. **Version.** This repo has none. Pick: `0.1.<Actions run number>` for broker and agent images; images in
   the library are named `<project>-<date>-<sha>`.
