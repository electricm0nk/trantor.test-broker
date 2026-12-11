---
title: STC-01 — Progress
bundle_id: STC-01
artifact_type: progress
---

# STC-01 — Progress

## Status matrix

| Epic | Complete | Partial | Blocked | Not started | Cards |
|---|---:|---:|---:|---:|---|
| 1 | 3 | 0 | 0 | 0 | TB-16..TB-18 |
| 2 | 2 | 0 | 0 | 2 | TB-19..TB-22 |
| 3 | 0 | 0 | 0 | 2 | TB-23..TB-24 |
| 4 | 0 | 1 | 0 | 4 | TB-25..TB-29 |
| 5 | 0 | 0 | 0 | 4 | TB-30..TB-33 |
| 6 | 1 | 0 | 0 | 2 | TB-34..TB-36 |
| 7 | 0 | 0 | 0 | 3 | TB-37..TB-39 |
| 8 | 1 | 0 | 0 | 2 | TB-40..TB-42 |
| 9 | 0 | 0 | 0 | 3 | TB-43..TB-45 |
| 10 | 0 | 0 | 0 | 3 | TB-46..TB-48 |
| 11 | 0 | 0 | 0 | 2 | TB-49..TB-50 |
| 12 | 0 | 0 | 0 | 1 | TB-51 |
| **Total** | **5** | **0** | **0** | **31** | |

## Cycle log

### Cycle 0 — package built; unattended mode acknowledged (2026-12-11)

- The owner left for the weekend and directed: keep the project moving without them (D-6). This bundle runs in
  **unattended mode**: default-and-flag, no questions, blockers recorded not raised, closure is a goal.
- Provisional decisions D-1 to D-5 taken from the scope draft's picks; TB-1 commented and kept open with `needs-todd`.
- YouTrack: Epic TB-15, work cards TB-16..TB-51, board `test-broker STC-01`; intake TB-2..TB-14 closed with comments.
- Likely owner-decision points and their safe defaults while unanswered:
  - **E6.1 datacenter firewall:** prepare the rule set and the exact owner command; tag `needs-todd`; do not touch
    Proxmox. Elastic work (E6.3, E7) waits; broker-side provider code (E6.2) continues against a fake API.
  - **E2.3 / E3.1 / E4.4 `terminus.infra` PRs:** open them complete with CI green, tag `needs-todd`, continue with
    code-only cycles.
  - **Codex PRs (E5.1 and later):** check for overlapping open codex PRs first; open the PR, tag `needs-todd`.
  - **D-4 (tripbinder/fourdogs flow):** open PRs and wait.
  - **Missing Vault paths** (`hermes/test-broker/*` absent at authoring): record the check and the owner script to
    run; continue with cycles that do not need them.
- Ready now: E1.1, E1.2, E1.3.

### Cycle E4.2 — broker HTTP API, auth, status, metrics (TB-26) complete

- 5 tests, 33 total green. Default-and-flag: POST /lease takes the first free machine; routing is E4.3. Receipt: `artifacts/epic_4/E4.2_cycle_receipt.md`.

### Cycle E4.3 - providers, health, quarantine, routing, idle shut-off (TB-27) complete

- 32 scoped tests, 108 total green. Default-and-flag: idle shut-off ignores min_warm on fast slots; health.py adds free/dirty->quarantine edges itself. Not wired into broker/api.py (outside the file list); see receipt Notes. Receipt: `artifacts/epic_4/E4.3_cycle_receipt.md`.

### Cycle E6.2 - Proxmox provider (TB-35) complete

- 14 scoped tests (`-k proxmox`), 140 total green against a fake Proxmox API. Default-and-flag: template = VM named as the pool image; min_warm applies to elastic VMs per pool. Not wired into the broker yet. Receipt: `artifacts/epic_6/E6.2_cycle_receipt.md`.

### Cycle E6.2-fix - Proxmox provider rework (TB-35) complete

- Clones now get `net0` `firewall=1`, public nameservers, `ip=dhcp`, cpuunits 100, VM firewall `enable`+`dhcp` and the `test-fence` rule, all read back; unconfirmed fence destroys the clone and refuses the lease. 22 proxmox tests, 159 total, fake API only. See Rework section of `artifacts/epic_6/E6.2_cycle_receipt.md`.

### Cycle E6.1 - Proxmox fence (TB-34) blocked-escalated

- Pool `test`, token rights (16 privileges on pool, storage, bridge only, no Sys.*) and group `test-fence` verified live read-only from Hermes. Rules and datacenter state are unreadable by the token (403 Sys.Audit, intended). Prepared `ops/owner/proxmox-datacenter-firewall.sh` and `ops/owner/proxmox-fence-proof.sh`; card tagged `needs-todd` with the commands. Receipt: `artifacts/epic_6/E6.1_cycle_receipt.md`.

### Cycle E4.3-wire - broker process wiring (TB-27 rework) complete

- `python -m broker` now loads and validates `pools.yml`/`machines.yml`, builds the terminus provider (`BROKER_AGENT_DIR`: `token`, `url`) and the Proxmox provider (`BROKER_PROXMOX_DIR`, disabled when absent), routes `POST /lease` through `Router`, runs `Monitor.tick` plus the elastic step and the daily p99 job on a timer thread (`BROKER_TICK_S`, 60 s), seeds caps from `pools.yml` `kinds`, and exits 0 on SIGTERM. A subprocess integration test proves a lease and the loop's reset (170 tests pass). Code commit 4f43947. Remaining: E9.2 `/hosts` wiring (deferral emitted); terminus.infra manifests need the agent and Proxmox secret mounts (exact change in the E4.3 receipt Rework section, owner/orchestrator). Receipt: `artifacts/epic_4/E4.3_cycle_receipt.md` (Rework).

### Cycle E4.4 - release path to k3s (TB-28) partial

- Image `ghcr.io/electricm0nk/test-broker:0.1.1` built by release run 48818466340 (run number 1: it is per workflow). terminus.infra PR 372 merged (4 of 4 checks green): namespace, PVC, ExternalSecrets, Deployment, Service, cert, ingress, Argo app (auto-sync off), ServiceMonitor and 3 alerts. The promote job and Temporal ReleaseWorkflow did not run: repo secrets `TERMINUS_INFRA_TOKEN`, `TS_OAUTH_CLIENT_ID`, `TS_OAUTH_SECRET` are missing on this repo (owner step, exact commands in the receipt). Receipt: `artifacts/epic_4/E4.4_cycle_receipt.md`.

### Cycle E4.4e - guest login user is ubuntu (TB-28) complete

- Defect: the broker used `vm-runner` (the Terminus host account) as the guests' login. Now `Machine.user` from the pool's `guest_user` (default `ubuntu`, validated); probe and lease response share it; temporary hosts keep their `user`. Vault path for the guest key is `hermes/test-broker/guest-ssh` (earlier entries and receipts saying `vm-runner-ssh` are superseded). terminus.infra PR 377 updated, checks green, not merged. 200 tests pass. Receipt: `artifacts/epic_4/E4.4e_cycle_receipt.md`.

### Cycle E4.4d - ssh key for the health probe, guest ssh ports for k3s (TB-28) complete

- Broker: `BROKER_SSH_DIR` (default `/run/broker-ssh`, files `private_key`, `known_hosts`) feeds `ssh_probe` with `-i`, pinned known_hosts, StrictHostKeyChecking, IdentitiesOnly; absent keeps keyless probes with one warning; an open-mode key is copied to a 0600 temp file. 196 tests pass. Dockerfile now installs openssh-client (new release image needed). terminus.infra PR 377 (4 of 4 green, not merged): ExternalSecret `test-broker-ssh` mounted at `/run/broker-ssh`, and guest ssh ports opened to the k3s nodes via the role's `agent_clients`. Owner: key pair, Vault `hermes/test-broker/vm-runner-ssh`, public key in `guest_authorized_keys` (a change rebuilds the guests). Receipt: `artifacts/epic_4/E4.4d_cycle_receipt.md`.

### Cycle E4.4c - agent and Proxmox secret mounts (TB-28) complete

- terminus.infra PR 376 (open, 4 of 4 checks green, not merged): ExternalSecrets `test-broker-agent` (token from `test-broker/agent`, url `http://10.0.0.8:8480`) and `test-broker-proxmox`, mounted read-only at `/run/broker-agent` and `/run/broker-proxmox`; env defaults already match. `external-secrets-policy` is not in code: owner must grant `hermes/data/test-broker/*` and metadata. E4.5 still needs a vm-runner ssh key (proposed `hermes/test-broker/vm-runner-ssh`) and ufw rules for guest ssh ports 2222/2223 for the k3s nodes. Receipt: `artifacts/epic_4/E4.4c_cycle_receipt.md`.

### Cycle E2.3 - terminus.infra: agent, deploy lock, ufw, scrape (TB-21) partial

- terminus.infra PR 373 open, 5 checks green; role `lab_test_agent`, flock in `provision-guests.yml`, Vault token via AppRole, scrape `terminus-node`. Merge refused by the permission check (`gh pr merge 373 ...`, D-11 notwithstanding), so no deploy yet; card tagged `needs-todd` with the exact steps. Default-and-flag: agent code copied into the role; agent metrics ride the node exporter textfile; `images: []` so resets are refused until the overlay layout is matched. Receipt: `artifacts/epic_2/E2.3_cycle_receipt.md`.

### Cycle E2.3b - terminus.infra follow-up for the agent (TB-21) partial

- Deploy run 48819426997 recorded in the E2.3 receipt (success, guests untouched, ssh_ok=False image= for both). terminus.infra PR 375 open, 4 checks green, not merged: agent copy re-synced to 006c3b0d015f, slot `disk`/`size_gib: 160`, `agent_images` {codex-tools: current gold file}, fence accept for ssh ports 2222/2223. Remainder: orchestrator merge and deploy; then the deploy log must show `ssh_ok=True` and a non-empty image for both guests. Default-and-flag: `disk` is `test-NN/disk.qcow2` relative to overlay_dir `/home/vm-runner/guests`.

### Cycle E7.1 - image library builder (TB-37) partial

- `builder/` pipeline (base script, per-repo tools/warm-up at one pinned commit, flatten, secret scan that refuses, smoke hook, upload, sha256 in `config/images.yml`, last good kept) with 24 tests against a fake backend (186 total); live pieces in `builder/live.py` untested; Semaphore job definition `ops/semaphore/build-image.yml`. The `test-image/` contract for E7.2, E8.2, E8.3 is `builder/README.md`. Remainder: live build after the fence proof (TB-34). Receipt: `artifacts/epic_7/E7.1_cycle_receipt.md`.

### Cycle E8.3 - fourdogs test image (TB-42) partial

- Three PRs open, checks green, owner merge: fourdogs-central#238, fourdogs-central-ui#96, central-mcp-server#15 (each adds `test-image/`; the MCP one also a pytest workflow, 92 passed). `config/images.yml` has the `fourdogs` entry with the two other repos as `extra_repos`. Remainder: owner merge; image build and the three timed `lab-lease` runs wait on TB-34. Receipt: `artifacts/epic_8/E8.3_cycle_receipt.md`.
- E8.2 (TB-41, partial): tripbinder PR 103 adds `test-image/` (pins, tools, warm-up, check.sh); CI green; owner merges (`gh pr merge 103 -R electricm0nk/tripbinder --squash`). Live build, publish and timed lab-lease run remain (after TB-34). Postgres mirror on GHCR is private; warm-up falls back to Docker Hub. Receipt `artifacts/epic_8/E8.2_cycle_receipt.md`.

- `test-image/` for codex: codex PR 446 (checks green, owner merge pending); tools/warm-up unrun until E7.3's build. Receipt: `artifacts/epic_7/E7.2_cycle_receipt.md`.

### Cycle E5.1 - codex run_tests.sh shadow mode (TB-30) partial

- codex PR 445 (branch `tb-stc01-5.1`) open, 5 of 5 checks green, not merged: owner merge (D-4). `run_tests.sh` reads the broker's `GET /status` in the background (5 s timeout, token from `TEST_BROKER_TOKEN_FILE`) and records `shadow.would_grant` beside the lock files' choice; broker down or URL unset changes nothing; `RUN_TESTS_GUESTS` set empty is logged as `forced_empty` and counted in `--usage`. 20 door tests pass. Default-and-flag: GET /status instead of POST /lease (no dry-run exists; a lease would take and reset a machine). Receipt: `artifacts/epic_5/E5.1_cycle_receipt.md`.

## TODO

33 criteria (`epic-breakdown.md`).

## DONE

- E1.1 (TB-16): skeleton, CI green (run 48814489010), config schemas; receipt `artifacts/epic_1/E1.1_cycle_receipt.md`.
- E1.3 (TB-18): the 170 empty-guest-list runs explained and counted (40 smoke, 90 local-only input, 39 forced, 1 probe); receipt `artifacts/epic_1/E1.3_cycle_receipt.md`, findings `E1.3_findings.md`.
- E4.1 (TB-25): SQLite lease store and state machine, 16 scoped tests; receipt `artifacts/epic_4/E4.1_cycle_receipt.md`.
- E2.1 (TB-19): agent `GET /guests`, `GET /metrics`, bearer token (401 otherwise), 20 tests against a fake libvirt layer; receipt `artifacts/epic_2/E2.1_cycle_receipt.md`. Real `Virsh` layer not yet run on a live libvirt (E2.3/E2.4).
- E1.2 (TB-17): the 30 failed sends were 3 episodes, each ended by a reset of the failing guest; 1 classified out of disk, 29 unproven (door lacked the check or version unknown). Health floor 10 GB free, reset on release under 20 GB (D-1.2-1, provisional); receipt `artifacts/epic_1/E1.2_cycle_receipt.md`, findings `E1.2_findings.md`.
- E8.1 (TB-40): `lab-lease run|status` single-file client, 4 tests against a real broker and a stand-in ssh; any non-200 from the broker runs locally (default-and-flag); receipt `artifacts/epic_8/E8.1_cycle_receipt.md`. Not yet run against a real guest (E8.2).
- E2.2 (TB-20): agent `POST /guests/<slot>/reset` (image or null = blank), `GET /jobs/<id>`, 409 on deploy lock or running reset, 400 on unapproved image; 25 tests in the criterion's `-k` selection, 40 in `tests/agent`; receipt `artifacts/epic_2/E2.2_cycle_receipt.md`. Not run on live libvirt (E2.3/E2.4). Pre-existing: `ruff check .` flags 3 items in E1.3's `classify.py` artifact.
- E9.1 (TB-43): `python -m agent.join join|drain`, fence self-check, heartbeat 30 s, drain; 18 tests in the criterion's `-k` selection, 58 in `tests/agent`; receipt `artifacts/epic_9/E9.1_cycle_receipt.md`. Default-and-flag broker contract for E9.2 is in the receipt notes (PUT reply carries `leases`). Not run on a live laptop (E9.3).
- E4.4 (TB-28, partial): first image 0.1.1, PR 372 merged; E4.4b: terminus.infra PR 374 open (Semaphore seed/verify templates, playbooks, tofu, verifier Role; checks green), awaiting orchestrator merge, tofu apply, and owner GitHub secrets (TERMINUS_INFRA_TOKEN, TS_OAUTH_CLIENT_ID, TS_OAUTH_SECRET). Whether external-secrets-policy grants hermes/data/test-broker/* is unproven (policy not in code, AppRole 403); the verifier asserts it.
- E4.3 (TB-27): terminus provider, health checks, quarantine with one reset, routing, idle shut-off; receipt `artifacts/epic_4/E4.3_cycle_receipt.md`. Wired into the process by E4.3-wire (Rework section).
- E9.2 (TB-44): `broker/hosts.py` registry (join/heartbeat/drain/leave, 90 s expiry ends leases, median-seconds scoring per image); 9 tests in the criterion's `-k` selection, 61 in `tests/broker`; receipt `artifacts/epic_9/E9.2_cycle_receipt.md`. Default-and-flag: approval row holds `token_sha256`, slots are tier `temporary` machines. Not yet routed by `api.py` or `routing.py`.
- E6.2 (TB-35): `broker/providers/proxmox.py` clone/fence/start/health/destroy, budget, idle reap, start sweep; receipt `artifacts/epic_6/E6.2_cycle_receipt.md`. Fake API only; not run on live Proxmox.

## DISCOVERED

- E4.4: Actions run numbers are per workflow, so the first release image is `0.1.1` (the earlier DISCOVERED note was wrong). ReleaseWorkflow also needs Semaphore project 3 templates `seed-test-broker-secrets` and `verify-test-broker-deploy` (playbooks plus tofu entries) that D-11's file list for E4.4 does not allow; a second terminus.infra PR is needed before the first release can complete. The broker had no process entrypoint; `broker/__main__.py` was added (health/routing loop still unwired).

- E1.3: the 170 runs are not a cargo-guard bypass (the door counted their cargo); agents forced local with `RUN_TESTS_GUESTS=` per the STC-47 prefix rule and the smoke note. Fix lives in E5.3 (`--needs`), E7 (Xvfb in image), E10.1 (count rule); see findings.
- E1.2: guest disks are 160 GiB now while `terminus.infra` says `disk_gb: 80`; owner to reconcile. The test door does not log why a send failed, so E4.3 and the agent must record it.
- E4.3: follow-ups outside its file list: wire Router/Monitor into broker/api.py and a 60 s loop; add `broker.providers` to pyproject `packages`; fold the quarantine edges into leases.py TRANSITIONS; the broker needs an ssh key for the guests (probe untested live).
- E9.2: follow-ups outside its file list, needed before E9.3: `broker/api.py` routes `/hosts` to `broker.hosts.handle` before the project-token check, calls `Hosts.sweep()` in its loop, merges `Hosts.ssh` into its machine map, feeds `Hosts.record_run`; `Router` treats tier `temporary` as a third tier using `Hosts.order`; `config/check.py` validates `temporary_hosts`.
- E6.1: `broker/providers/proxmox.py` create() never sets `firewall=1` on net0 (fence inert without it), nor a public nameserver or `dhcp=1`; fix before the first elastic lease.
- E2.2-fix: agent takes per-slot `disk`/`size_gib` and an `images` map (name -> backing path); ssh_ok False cause is the vm-runner nftables fence rejecting 127.0.0.0/8. E2.3b (terminus.infra) must add `ip daddr 127.0.0.1 tcp dport { 2222, 2223 } accept` before the reject in chain `fence`, set `agent_slots` disk/size_gib, `agent_images` as a map, and re-sync the agent copy. Details in the E2.2 receipt Rework section.
- E2.3: the agent's overlay layout (fixed on the agent side by E2.2-fix) (`<overlay_dir>/<slot>.qcow2`, backing-image size) does not match the guests' (`guests/<name>/disk.qcow2`, 80 GB in the playbook, 160 GiB live). An `agent/` cycle must add a per-slot overlay path and a size before E2.4 can prove a reset; the role's `agent_images` stays `[]` until then. The agent code in terminus.infra is a copy (`SOURCE` holds the commit) and needs a re-sync per agent change.

- E7.1: the Proxmox API token cannot export a VM disk, so the builder needs a host-level credential (`PVE_SSH`) for `qm`, `pvesm path`, `qemu-img`; owner decision, listed in `builder/README.md`. Fourdogs is one image fed by three repos (`extra_repos` in `images.yml`).

## Open blockers

- E5.1 (TB-30): owner merges codex PR 445 into `develop`, then sets `TEST_BROKER_URL` and `TEST_BROKER_TOKEN_FILE` in `~/.config/codex/test-guests.env` on Hermes.

- E7.2 (TB-38): owner merges codex PR 446: `gh pr merge 446 -R electricm0nk/codex --squash`.

- E2.3 (TB-21): `gh pr merge 373 -R electricm0nk/terminus.infra --squash --delete-branch` was refused by the session permission check (D-11 notwithstanding); the merge triggers `Deploy terminus KVM host`. Steps are in the PR comment and on the card.
- E6.1 (TB-34): owner runs `APPLY=1 ops/owner/proxmox-datacenter-firewall.sh`, then `TEMPLATE=<vmid> ops/owner/proxmox-fence-proof.sh`. Gates E6.3 and E7.1.
