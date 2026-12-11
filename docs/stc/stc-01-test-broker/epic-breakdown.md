---
title: STC-01 — Epic breakdown
bundle_id: STC-01
artifact_type: epic-breakdown
date: 2026-12-11
---

# STC-01 — Epic breakdown

## Parallel/serial map

Epic TB-15 holds the 36 work cards as subtasks. `Parallel?` names the cycles that must be `complete` first. **Owner** = the cycle prepares everything, then waits on the owner (tag `needs-todd` at that point). **Gate** = date gate: not dispatched before the date; not a blocker.

| Cycle | Card | Parallel? | Tier | Notes |
|---|---|---|---|---|
| E1.1 Repo skeleton, CI and config schemas | TB-16 | yes-always | sonnet | files: pyproject.toml, broker/, agent/, lease/, builder/, config/, tests/, .github/workflows/ci.yml |
| E1.2 Investigate failed sends to test guests and guest disk use | TB-17 | yes-always | sonnet | files: docs/stc/stc-01-test-broker/artifacts/epic_1/ only (read-only on Hermes and guests) |
| E1.3 Investigate the 170 codex runs with an empty guest list | TB-18 | yes-always | sonnet | files: docs/stc/stc-01-test-broker/artifacts/epic_1/ only (read-only on Hermes and the codex repo) |
| E2.1 lab-test-agent: guest list, health, metrics, token | TB-19 | yes-after-E1.1 | sonnet | files: agent/, tests/agent/ |
| E2.2 lab-test-agent: reset with image, jobs, deploy lock, blank slot | TB-20 | yes-after-E2.1 | sonnet | files: agent/, tests/agent/ |
| E2.3 terminus.infra: install the agent, deploy lock, ufw, scrape | TB-21 | yes-after-E2.2 | sonnet | **Owner**; files: terminus.infra: platforms/terminus/ansible/ (playbooks/provision-guests.yml and a new agent role), Prometheus scrape config |
| E2.4 Live proof of agent resets on terminus | TB-22 | yes-after-E2.3 | sonnet | files: docs/stc/stc-01-test-broker/artifacts/epic_2/ |
| E3.1 terminus.infra: third slot, 12 vCPU / 48 GiB limit, blank by default | TB-23 | yes-after-E2.4 | sonnet | **Owner**; files: terminus.infra: platforms/terminus/ansible/; trantor.lab: docs/runbooks/terminus-kvm-host.md |
| E3.2 Live proof: three slots, any image, blank slots hold no memory | TB-24 | yes-after-E3.1 | sonnet | files: docs/stc/stc-01-test-broker/artifacts/epic_3/ |
| E4.1 Broker lease store and state machine | TB-25 | yes-after-E1.1 | sonnet | files: broker/leases.py, broker/store.py, tests/broker/ |
| E4.2 Broker HTTP API, auth, status, metrics, restart recovery | TB-26 | yes-after-E4.1 | sonnet | files: broker/api.py, broker/auth.py, broker/metrics.py, tests/broker/ |
| E4.3 Providers, terminus provider, health, quarantine, routing, idle shut-off | TB-27 | yes-after-E4.2, E2.2 | sonnet | files: broker/providers/, broker/health.py, broker/routing.py, tests/broker/ |
| E4.4 Release path to k3s: image, manifests, Argo, ReleaseWorkflow, alerts | TB-28 | yes-after-E4.2 | sonnet | **Owner**; files: Dockerfile, .github/workflows/release.yml; terminus.infra: platforms/k3s/argocd/apps/test-broker.yaml, platforms/k3s/manifests/test-broker/ |
| E4.5 Deployed smoke test from Hermes | TB-29 | yes-after-E4.4, E4.3, E2.4 | sonnet | files: docs/stc/stc-01-test-broker/artifacts/epic_4/ |
| E5.1 Codex run_tests.sh shadow mode | TB-30 | yes-after-E4.5 | sonnet | **Owner**; files: codex: scripts/run_tests.sh and its tests |
| E5.2 Shadow-week report | TB-31 | yes-after-E5.1 | sonnet | **Gate**: At least 7 days of shadow data after 5.1 is merged.; files: docs/stc/stc-01-test-broker/artifacts/epic_5/ |
| E5.3 Codex cut-over to leases | TB-32 | yes-after-E5.2 | sonnet | **Owner**; files: codex: scripts/run_tests.sh and its tests |
| E5.4 Retire the Semaphore reset path | TB-33 | yes-after-E5.3 | sonnet | **Owner**; files: trantor.lab: docs/runbooks/terminus-kvm-host.md, docs/runbooks/agent-vault-access.md; codex: any remaining reset callers |
| E6.1 Proxmox fence, pool, token, cpuunits; proof from inside a VM | TB-34 | yes-after-E1.1 | sonnet | **Owner**; files: ops/owner/, docs/stc/stc-01-test-broker/artifacts/epic_6/ |
| E6.2 Proxmox provider: clone, start, health, destroy, budget, idle destroy | TB-35 | yes-after-E4.3 | sonnet | files: broker/providers/proxmox.py, tests/broker/ |
| E6.3 Live elastic codex clones and their timings | TB-36 | yes-after-E6.1, E6.2, E4.5, E7.3 | sonnet | files: docs/stc/stc-01-test-broker/artifacts/epic_6/ |
| E7.1 Image library builder | TB-37 | yes-after-E6.1 | sonnet | files: builder/, config/images.yml, tests/builder/ |
| E7.2 Codex test-image folder | TB-38 | yes-after-E7.1 | sonnet | **Owner**; files: codex: test-image/ |
| E7.3 Publish the codex image; agent fetch; Proxmox template; replace gold image | TB-39 | yes-after-E7.2, E2.2 | sonnet | files: agent/, builder/, config/images.yml, docs/stc/stc-01-test-broker/artifacts/epic_7/ |
| E8.1 lab-lease client | TB-40 | yes-after-E4.2 | sonnet | files: lease/lab_lease.py, tests/lease/ |
| E8.2 tripbinder test image and a real run | TB-41 | yes-after-E8.1, E7.1 | sonnet | **Owner**; files: tripbinder: test-image/; config/images.yml, config/pools.yml |
| E8.3 fourdogs test image and real runs for API, UI and MCP | TB-42 | yes-after-E8.1, E7.1 | sonnet | **Owner**; files: fourdogs-central, fourdogs-central-ui, central-mcp-server: test-image/; config/ |
| E9.1 Agent join mode for temporary hosts | TB-43 | yes-after-E2.2 | sonnet | files: agent/, tests/agent/ |
| E9.2 Broker host registry for temporary hosts | TB-44 | yes-after-E4.3 | sonnet | files: broker/hosts.py, config/machines.yml, tests/broker/ |
| E9.3 Live laptop trial | TB-45 | yes-after-E9.1, E9.2, E4.5 | sonnet | **Owner**; files: docs/stc/stc-01-test-broker/artifacts/epic_9/ |
| E10.1 Strict local fallback on Hermes | TB-46 | yes-after-E5.3, E6.3, E1.3 | sonnet | **Owner**; **Gate**: Local fallback under 10 % of codex runs for 14 days (broker metrics).; files: codex: scripts/run_tests.sh, compile-cache.sh; terminus.infra: Prometheus rules |
| E10.2 Hermes to 12 vCPU / 64 GiB and a 14-day watch | TB-47 | yes-after-E10.1 | sonnet | **Owner**; **Gate**: 14 days after the resize.; files: docs/stc/stc-01-test-broker/artifacts/epic_10/ |
| E10.3 Hermes to 8 vCPU / 48 GiB if the peak stayed under 32 GiB | TB-48 | yes-after-E10.2 | sonnet | **Owner**; files: docs/stc/stc-01-test-broker/artifacts/epic_10/; trantor.lab: docs/architecture/hardware.md |
| E11.1 Lab docs for the broker | TB-49 | yes-after-E5.4 | sonnet | files: trantor.lab: docs/runbooks/test-broker.md, docs/runbooks/_index.md, docs/architecture/services.md, docs/reference/vault-paths.md, connection-strings.md, source-of-truth-map.md, docs/architecture/hardware.md |
| E11.2 Experiment review | TB-50 | yes-after-E5.3, E8.2, E8.3, E10.2 | opus | **Gate**: 4 weeks after the codex cut-over (5.3).; files: docs/stc/stc-01-test-broker/artifacts/epic_11/; trantor.lab: a dated review page |
| E12.1 Closure | TB-51 | yes-after-E2.4, E3.2, E4.5, E5.4, E6.3, E7.3, E8.2, E8.3, E9.3, E10.3, E11.1, E11.2, E1.2 | opus | files: docs/stc/stc-01-test-broker/, docs/retro/ |

### File-touch partitions (enforced by the orchestrator)

- `agent/` cycles (E2.1, E2.2, E7.3, E9.1) run one at a time.
- `broker/` cycles may run together only on disjoint files and each in its own worktree: E6.2 (`broker/providers/proxmox.py`) and E9.2 (`broker/hosts.py`) may run in parallel after E4.3; E4.1 → E4.2 → E4.3 are serial.
- Cycles in another repo (`terminus.infra`, `codex`, `tripbinder`, the three `fourdogs` repos, `trantor.lab`) each work on their own branch `tb-stc01-<cycle>` in a fresh clone or worktree of that repo.
- Read-only cycles (E1.2, E1.3) write only under `artifacts/epic_1/` and may run beside anything.

### Cross-bundle parallel

The codex repo runs its own STC bundles on `tranche-N` branches. E5.1, E5.3, E7.2 and E10.1 touch only `scripts/run_tests.sh`, `scripts/compile-cache.sh` and `test-image/` there, as PRs into `develop`; before opening one, the cycle checks open codex PRs for the same files and records any overlap in its receipt instead of rebasing over another bundle's work.

### Ready at launch (2026-12-11)

No owner step, no date gate, prerequisites met: **E1.1, E1.2, E1.3**. After E1.1: E2.1, E4.1. Reachable without the owner after that: E2.2, E4.2, E4.3, E6.2, E8.1, E9.1, E9.2. Everything else waits on an owner step (Proxmox script, `terminus.infra` and codex merges, the Hermes reboot) or a date gate.

## Criteria

### Epic 1 — Foundation and investigations

**E1.1 Repo skeleton, CI and config schemas** — card TB-16; serves TB-2, TB-4; tier sonnet

- Acceptance: `pip install -e .[dev] && pytest -q && ruff check .` pass locally and in GitHub Actions (hosted runner) on the bundle branch; `config/pools.yml` and `config/machines.yml` exist with the codex/tripbinder/fourdogs pools and the two current `terminus` guests, and `python3 -m config.check` (or the repo's equivalent) rejects a pool with an unknown tier, a missing image, or a budget over 64 GiB, each proven by a test.
- Files: pyproject.toml, broker/, agent/, lease/, builder/, config/, tests/, .github/workflows/ci.yml

**E1.2 Investigate failed sends to test guests and guest disk use** — card TB-17; serves TB-12; tier sonnet

- Acceptance: A findings note in `artifacts/epic_1/` names the cause of the 30 failed sends (2026-12-07 to 2026-12-10, mostly `test-02`) from the Hermes result files and guest state, with each figure's command and denominator, and states the disk threshold and health check E4.3 must use. No secret, webhook address or Semaphore task object appears in it.
- Files: docs/stc/stc-01-test-broker/artifacts/epic_1/ only (read-only on Hermes and guests)

**E1.3 Investigate the 170 codex runs with an empty guest list** — card TB-18; serves TB-13; tier sonnet

- Acceptance: A findings note in `artifacts/epic_1/` explains why 170 codex runs set the guest list empty (callers, env, scripts named with paths at `origin/develop`), counts them by cause so the counts sum to 170, and states the change E5.3 or E10.1 needs to close the bypass.
- Files: docs/stc/stc-01-test-broker/artifacts/epic_1/ only (read-only on Hermes and the codex repo)

### Epic 2 — lab-test-agent on terminus

**E2.1 lab-test-agent: guest list, health, metrics, token** — card TB-19; serves TB-2; tier sonnet

- Acceptance: `GET /guests` returns per guest: running, SSH answering on its local port, overlay free disk, image id, reset in progress, deploy lock held; `GET /metrics` serves Prometheus text with guest states, reset count and time, host CPU busy, peak memory and disk per guest; every call without the bearer token gets 401. Tests drive the agent against a fake libvirt layer in `tests/` only; no fake code in `agent/`.
- Files: agent/, tests/agent/

**E2.2 lab-test-agent: reset with image, jobs, deploy lock, blank slot** — card TB-20; serves TB-2, TB-3; tier sonnet

- Acceptance: `POST /guests/<slot>/reset {image}` returns a job id and recreates the overlay from a library image on the local approved list, boots with the existing cloud-init seed, waits for SSH; `{"image": null}` powers the guest off and leaves it blank; it is refused (409) while the deploy `flock` is held or a reset runs, and refuses (400) an image not on the list; `GET /jobs/<id>` reports state and seconds. Each refusal has a test.
- Files: agent/, tests/agent/

**E2.3 terminus.infra: install the agent, deploy lock, ufw, scrape** — card TB-21; serves TB-2; tier sonnet

- Acceptance: A `terminus.infra` PR (branch `tb-stc01-2.3`) installs the agent as a systemd unit run by `vm-runner`, wraps `provision-guests.yml` in a `flock` under `/run`, opens one ufw port to the k3s node source addresses only, adds node exporter and a Prometheus scrape of `terminus` and the agent, and reads the agent token from Vault `hermes/test-broker/agent`. CI green; PR open with the owner-step comment.
- Files: terminus.infra: platforms/terminus/ansible/ (playbooks/provision-guests.yml and a new agent role), Prometheus scrape config
- Owner step: Owner merges the `terminus.infra` PR and runs `Deploy terminus KVM host`.

**E2.4 Live proof of agent resets on terminus** — card TB-22; serves TB-2; tier sonnet

- Acceptance: From Hermes: an agent reset of each existing guest gives a new SSH host key and a clean disk (before/after fingerprints and `df` in the receipt); a reset during a held deploy lock gets 409; reset seconds are measured for both guests and set beside the 41-50 s webhook path; Prometheus shows the `terminus` targets up.
- Files: docs/stc/stc-01-test-broker/artifacts/epic_2/

### Epic 3 — terminus fast tier

**E3.1 terminus.infra: third slot, 12 vCPU / 48 GiB limit, blank by default** — card TB-23; serves TB-3; tier sonnet

- Acceptance: A `terminus.infra` PR adds `test-03` (SSH port 2224, ufw Hermes-only), sets the guest limit to 12 vCPU / 48 GiB, and leaves slots blank until the broker asks; the `terminus` runbook in `trantor.lab` states the new limit and slot list.
- Files: terminus.infra: platforms/terminus/ansible/; trantor.lab: docs/runbooks/terminus-kvm-host.md
- Owner step: Owner merges the `terminus.infra` PR, runs the deploy, and confirms the 12 vCPU / 48 GiB limit.

**E3.2 Live proof: three slots, any image, blank slots hold no memory** — card TB-24; serves TB-3; tier sonnet

- Acceptance: Through the agent only: each of the 3 slots boots a named image and answers SSH; a blank slot's memory use on the host is measured as zero guest RSS (command and output in the receipt).
- Files: docs/stc/stc-01-test-broker/artifacts/epic_3/

### Epic 4 — Broker core on k3s

**E4.1 Broker lease store and state machine** — card TB-25; serves TB-4; tier sonnet

- Acceptance: SQLite-backed leases with machine states free, leased, dirty, resetting, checking, quarantine; heartbeat 30 s and expiry after 90 s; a heartbeat or release on an ended lease gets 410 (fencing); caps from the kind table (25 min, 10 min, 15 min, 2.5 h, default 25 min, floor 10 min); a warning at 80 % of the cap and one extension; a daily job recomputes p99 per kind and tier. Every rule has a test with a fake clock.
- Files: broker/leases.py, broker/store.py, tests/broker/

**E4.2 Broker HTTP API, auth, status, metrics, restart recovery** — card TB-26; serves TB-4; tier sonnet

- Acceptance: `POST /lease`, `PUT /lease/<id>`, `DELETE /lease/<id>`, `GET /status`, `GET /metrics` as in design §4.3 and §4.8; each project token may lease only its own pools (403 otherwise); a restart keeps live leases and lets a client re-attach by lease id; no response or log line contains a token (test greps the captured log).
- Files: broker/api.py, broker/auth.py, broker/metrics.py, tests/broker/

**E4.3 Providers, terminus provider, health, quarantine, routing, idle shut-off** — card TB-27; serves TB-4, TB-3; tier sonnet

- Acceptance: A provider interface with the `terminus` provider calling `lab-test-agent`; health every 60 s and before hand-out (SSH banner, free disk over the E1.2 threshold, pool marker); a failed check or reported sync failure sends a fast machine to quarantine and one reset; routing gives the fastest free healthy machine allowed, honours `prefer: fast` with `wait`, and answers 409 with `starting` when it starts one; a fast slot idle 15 min (10 for tripbinder/fourdogs) is reset to blank. Tests use a fake agent in `tests/` only.
- Files: broker/providers/, broker/health.py, broker/routing.py, tests/broker/

**E4.4 Release path to k3s: image, manifests, Argo, ReleaseWorkflow, alerts** — card TB-28; serves TB-4; tier sonnet

- Acceptance: GitHub Actions builds and pushes `ghcr.io/electricm0nk/test-broker:0.1.<run>`; a `terminus.infra` PR adds namespace `test-broker`, PVC, ExternalSecret, Service, Argo app and the alert rules (quarantine over 15 min, broker down over 15 min, a pool refusing over 25 % a day) routed to YouTrack, following trantor.lab `docs/runbooks/cicd.md` (Temporal `ReleaseWorkflow`, no kubectl).
- Files: Dockerfile, .github/workflows/release.yml; terminus.infra: platforms/k3s/argocd/apps/test-broker.yaml, platforms/k3s/manifests/test-broker/
- Owner step: Owner merges the `terminus.infra` PR (manifests, Argo app, ExternalSecret) and confirms the ExternalSecret can read `hermes/test-broker/*`.

**E4.5 Deployed smoke test from Hermes** — card TB-29; serves TB-4; tier sonnet

- Acceptance: From Hermes against the deployed broker: lease a fast slot, heartbeat, release; a lease left without heartbeat is ended within 90-120 s and its machine reset; a late heartbeat gets 410; `/status` and `/metrics` show it. Commands and outputs in the receipt.
- Files: docs/stc/stc-01-test-broker/artifacts/epic_4/

### Epic 5 — Codex shadow week and cut-over

**E5.1 Codex run_tests.sh shadow mode** — card TB-30; serves TB-5; tier sonnet

- Acceptance: A codex PR (branch `tb-stc01-5.1`) makes `run_tests.sh` ask the broker with a 5 s timeout and log what it would have been given beside what the locks gave, while still using the locks; broker down changes nothing; the codex tests for the door pass.
- Files: codex: scripts/run_tests.sh and its tests
- Owner step: Owner merges the codex PR into `develop` (codex runs its own tranche STC flow).

**E5.2 Shadow-week report** — card TB-31; serves TB-5; tier sonnet

- Acceptance: A report compares, for every run in the window, the broker's answer with what the locks did: agreements, cases the broker would have avoided (dead holder, failed guest), cases it would have made worse; each count with its query and the window's run total.
- Files: docs/stc/stc-01-test-broker/artifacts/epic_5/
- Date gate: At least 7 days of shadow data after 5.1 is merged.

**E5.3 Codex cut-over to leases** — card TB-32; serves TB-6; tier sonnet

- Acceptance: `run_tests.sh` leases from the broker, heartbeats, releases with exit, seconds and `slot_wait_s`, reports sync failures, and tests locally when the broker does not answer within 5 s, keeping the lock path only for broker-down; the E1.3 bypass is closed or routed through the door; codex door tests pass.
- Files: codex: scripts/run_tests.sh and its tests
- Owner step: Owner merges the codex PR into `develop`.

**E5.4 Retire the Semaphore reset path** — card TB-33; serves TB-6; tier sonnet

- Acceptance: No codex script reads the reset webhook secret (grep at `origin/develop` returns nothing); the runbooks describe the agent reset path; the owner-step comment lists the exact templates and Vault path to delete.
- Files: trantor.lab: docs/runbooks/terminus-kvm-host.md, docs/runbooks/agent-vault-access.md; codex: any remaining reset callers
- Owner step: Owner deletes the Semaphore reset templates and the webhook secret `hermes/terminus/semaphore/guest-reset` (revoking a shared credential is the owner's).

### Epic 6 — Proxmox elastic tier

**E6.1 Proxmox fence, pool, token, cpuunits; proof from inside a VM** — card TB-34; serves TB-8; tier sonnet

- Acceptance: Pool `test`, token `test-broker@pve!broker` (Vault `hermes/test-broker/proxmox`) and group `test-fence` exist; a VM cloned into pool `test` with the group attached and `cpuunits` lower than service VMs cannot reach 10/8, 172.16/12, 192.168/16, 100.64/10 or 169.254/16, can resolve DNS and reach the internet, and accepts SSH from Hermes only (each probe's command and result in the receipt).
- Files: ops/owner/, docs/stc/stc-01-test-broker/artifacts/epic_6/
- Owner step: Owner runs `ops/owner/proxmox-test-pool.sh`, then enables the datacenter firewall with rules that keep host access (prepared by this cycle).

**E6.2 Proxmox provider: clone, start, health, destroy, budget, idle destroy** — card TB-35; serves TB-8; tier sonnet

- Acceptance: The `proxmox` provider clones from the pool's template into pool `test` with `test-fence` attached, starts, checks health, destroys; it refuses past the budget (max VMs, GiB, vCPU from `pools.yml`); an elastic VM idle 15 min is destroyed; `min_warm` is kept; on broker start any VM in pool `test` without a lease is destroyed. Tests use a fake Proxmox API in `tests/` only.
- Files: broker/providers/proxmox.py, tests/broker/

**E6.3 Live elastic codex clones and their timings** — card TB-36; serves TB-8; tier sonnet

- Acceptance: Through the deployed broker: a `codex` lease with no fast slot free gets an elastic clone; clone-to-SSH time over at least 5 clones, and a first `cargo test` run on a clone against the same run on a fast slot, are measured and reported with their commands.
- Files: docs/stc/stc-01-test-broker/artifacts/epic_6/

### Epic 7 — Test image library and the codex image

**E7.1 Image library builder** — card TB-37; serves TB-7; tier sonnet

- Acceptance: The builder boots a throwaway build VM (pool `test`, `test-fence`) from the Ubuntu 24.04 cloud image, runs the base script, the project's `test-image/` tools script at a pinned commit and its warm-up, flattens to `<project>-<date>-<sha>.qcow2`, refuses to publish if the secret scan finds keys, tokens or `.env` files (tested with a planted file), uploads to `vm-images` with the sha256 written to `config/images.yml`, smoke-runs it, and keeps the last good image.
- Files: builder/, config/images.yml, tests/builder/

**E7.2 Codex test-image folder** — card TB-38; serves TB-7; tier sonnet

- Acceptance: A codex PR adds `test-image/` with a tools script pinning Rust 1.96.0, Node 22, the Tauri libraries, sccache and mold, and a warm-up (`cargo fetch` and a dependency build of `develop`, `npm ci`, the PCGen oracle), checked against codex's CI file.
- Files: codex: test-image/
- Owner step: Owner merges the codex PR into `develop`.

**E7.3 Publish the codex image; agent fetch; Proxmox template; replace gold image** — card TB-39; serves TB-7; tier sonnet

- Acceptance: The `codex` image is built and published; the agent fetches library images and refuses one whose sha256 differs from `config/images.yml`; the image is imported as a Proxmox template in the reserved VMID range; it replaces the gold image on `terminus`; a smoke run passes on both providers.
- Files: agent/, builder/, config/images.yml, docs/stc/stc-01-test-broker/artifacts/epic_7/

### Epic 8 — lab-lease and other projects

**E8.1 lab-lease client** — card TB-40; serves TB-9; tier sonnet

- Acceptance: A single-file `lab-lease` with `run`, `status`: lease, heartbeat every 30 s, send the tree as a git bundle, run the command over SSH, stream output, release with exit and seconds, return the command's exit code; no broker answer in 5 s means run locally; tested end to end against a broker started in the test.
- Files: lease/lab_lease.py, tests/lease/

**E8.2 tripbinder test image and a real run** — card TB-41; serves TB-9, TB-7; tier sonnet

- Acceptance: A tripbinder PR adds `test-image/` (Rust stable with fmt and clippy, Flutter 3.47.5, Helm, Docker, Python 3; Postgres 17 and MinIO pre-pulled without leaving a pull token); the image is published; one real tripbinder test run through `lab-lease` passes, timed against the same run locally.
- Files: tripbinder: test-image/; config/images.yml, config/pools.yml
- Owner step: Owner merges the tripbinder PR (or names its own STC flow for it, decision D-4).

**E8.3 fourdogs test image and real runs for API, UI and MCP** — card TB-42; serves TB-9, TB-7; tier sonnet

- Acceptance: PRs add `test-image/` for the three repos (Go 1.25 and sqlc 1.30.0 with Postgres 16; Node 22; Python 3.12+ with uv and pytest); one `fourdogs` image is published; one real test run per repo through `lab-lease` passes, timed against local.
- Files: fourdogs-central, fourdogs-central-ui, central-mcp-server: test-image/; config/
- Owner step: Owner merges the PRs in fourdogs-central, fourdogs-central-ui and central-mcp-server (or names their own flow, D-4).

### Epic 9 — Temporary hosts

**E9.1 Agent join mode for temporary hosts** — card TB-43; serves TB-10; tier sonnet

- Acceptance: `lab-test-agent join` calls `POST /hosts` outbound with a host token, offers N slots of a stated size, heartbeats every 30 s, and `drain` stops new leases, waits for running ones, then leaves; it refuses to join unless its fence self-check passes (private, tailnet and link-local refused; DNS and internet work), each path tested.
- Files: agent/, tests/agent/

**E9.2 Broker host registry for temporary hosts** — card TB-44; serves TB-10; tier sonnet

- Acceptance: `POST /hosts` accepts only a host named in `machines.yml` with its token; a host without heartbeat for 90 s is dropped and its leases ended; drain is honoured; routing scores hosts by measured speed per image so a slow host is used last. Tests cover unknown host, expiry and scoring.
- Files: broker/hosts.py, config/machines.yml, tests/broker/

**E9.3 Live laptop trial** — card TB-45; serves TB-10; tier sonnet

- Acceptance: A laptop joins, passes the fence check, serves a real lease, drains cleanly, and when its network is cut the broker drops it within 90-120 s; each step's command and output in the receipt.
- Files: docs/stc/stc-01-test-broker/artifacts/epic_9/
- Owner step: Owner provides a laptop, names it, and approves its entry in `machines.yml`; a host token is minted for it.

### Epic 10 — Hermes shrink

**E10.1 Strict local fallback on Hermes** — card TB-46; serves TB-11, TB-13; tier sonnet

- Acceptance: `RUN_TESTS_MAX_CARGO` is 1, local runs cap `CARGO_BUILD_JOBS` (6), a Prometheus alert fires at 80 % memory on Hermes, and no codex cargo path bypasses the door (E1.3 cases rechecked to zero); the 14-day fallback figure is in the receipt with its query.
- Files: codex: scripts/run_tests.sh, compile-cache.sh; terminus.infra: Prometheus rules
- Owner step: Owner merges the codex and `terminus.infra` PRs.
- Date gate: Local fallback under 10 % of codex runs for 14 days (broker metrics).

**E10.2 Hermes to 12 vCPU / 64 GiB and a 14-day watch** — card TB-47; serves TB-11; tier sonnet

- Acceptance: Hermes runs at 12 vCPU / 64 GiB (read from Proxmox config and node exporter); the 14-day watch report gives memory peak, OOM events and agent behaviour with their queries.
- Files: docs/stc/stc-01-test-broker/artifacts/epic_10/
- Owner step: Owner resizes Hermes in Proxmox (needs a reboot; not before about 2026-12-18).
- Date gate: 14 days after the resize.

**E10.3 Hermes to 8 vCPU / 48 GiB if the peak stayed under 32 GiB** — card TB-48; serves TB-11; tier sonnet

- Acceptance: If the 10.2 peak stayed under 32 GiB, Hermes runs at 8 vCPU / 48 GiB and `hardware.md` records it; if not, the receipt shows the peak and the cycle records the size kept as the result (the criterion is the measured decision, not the smaller size).
- Files: docs/stc/stc-01-test-broker/artifacts/epic_10/; trantor.lab: docs/architecture/hardware.md
- Owner step: Owner resizes Hermes again (reboot).

### Epic 11 — Lab docs and experiment review

**E11.1 Lab docs for the broker** — card TB-49; serves TB-14; tier sonnet

- Acceptance: The trantor.lab pages listed are written or updated per the lab-documentation rules, `python3 scripts/validate_docs.py` passes, and no secret value appears.
- Files: trantor.lab: docs/runbooks/test-broker.md, docs/runbooks/_index.md, docs/architecture/services.md, docs/reference/vault-paths.md, connection-strings.md, source-of-truth-map.md, docs/architecture/hardware.md

**E11.2 Experiment review** — card TB-50; serves TB-14; tier opus

- Acceptance: A review measures design §8's four keep criteria (runs lost to stuck machines, local fallback, Hermes at step 3 or beyond, another project using it) and the measured items (clone time, starting policy, per-stage verify leases), each with its query and denominator, and ends with a keep, change or remove recommendation.
- Files: docs/stc/stc-01-test-broker/artifacts/epic_11/; trantor.lab: a dated review page
- Date gate: 4 weeks after the codex cut-over (5.3).

### Epic 12 — Closure

**E12.1 Closure** — card TB-51; serves TB-14; tier opus

- Acceptance: Every criterion and work card is complete; the retrospective `docs/retro/stc-01-test-broker-retrospective.md` (with its required YouTrack section) is written and cited from `references/README.md`; worktrees and branches swept; `stc-01-test-broker` merged into `main`; `release-notes.md` generated.
- Files: docs/stc/stc-01-test-broker/, docs/retro/
