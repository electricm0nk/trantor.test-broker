# Test machine broker: design proposal

**Repository:** `trantor.test-broker`. Moved here from `trantor.lab` (`docs/research/2026-12-10-test-machine-broker-design.md`, commit `f265715`) on 2026-12-11. YouTrack project `TB`, article TB-A-1.

**Owner:** Todd Hintzmann
**Current state (2026-12-22):** built and in service for `codex` and `tripbinder`. This document is still the design of record; the text below keeps its proposal wording. How it is set up today, with what is proven and what is open: `trantor.lab` `docs/architecture/test-broker.md` and `docs/runbooks/test-broker.md`.
**Status:** Proposal for the owner (YouTrack ENG-44, tag `needs-todd`). Nothing is built. Revised three times on 2026-12-10 after the owner's direction:
- a broker that controls traffic to the lab's test machines;
- for every project, not only codex, and run as a lab experiment;
- leases much shorter than 4 h, sized from real run times;
- `terminus` runs 24/7 and is treated as production; its guests are the fast tier;
- Hermes's large Proxmox allocation exists only to absorb codex test load. Shrink Hermes and make the test capacity elastic.
- Hermes has had as much as 170 GiB and still run out of memory; the owner attributes this mostly to test lanes.
- **Decided:** the broker runs on k3s.
- `terminus` stays walled off. It exposes a narrow API next to its resources; the broker gets no login, sudo or libvirt rights there.
- A **library of test VM images**, one per project (codex, tripbinder, fourdogs, …). Each is ready with that project's tools, started when needed and shut off when not.
- Temporary compute, such as a laptop, can join the pool for a while and leave again.
- Answers: `fourdogs` covers its UI, API and MCP server. `terminus` fast slots may boot any project's image. The `terminus` guests already yield to the owner's own work on the host.

**Written:** 2026-12-10
**Verified:** 2026-12-10. Sources:
- the codex scripts at `origin/develop` `695e4a98b4`;
- on the Hermes VM, read-only: the test door's config, locks and 849 result files (2026-12-05 to 2026-12-10);
- Prometheus (plain HTTP), 7 days of node exporter data for `hermes` and `trantor`;
- on `terminus`: hostname, ports and unit state.

The Proxmox VM config was not read through the Proxmox API.

This is a proposal, not deployment authority. The broker, the agent, the client, the image builder and the machine list live in this repository (`trantor.test-broker`). `terminus.infra` keeps what it already owns on `terminus`: the guests, their playbook, and installing the agent there. The codex client is `scripts/run_tests.sh` in the codex repository.

## 1. The short version

- **A test image library.** One image per project: `codex`, `tripbinder`, `fourdogs`, more later. Each is built with that project's tools and pre-warmed dependencies. A machine boots from the image when a request comes and is shut off when idle. One image file serves `terminus` and Proxmox alike (4.11).
- **Three tiers behind one broker.**
  - **Fast:** the `terminus` guests, about twice as fast as Hermes.
  - **Elastic:** Proxmox test VMs, created on demand and destroyed when idle.
  - **Burst:** rented machines elsewhere, later.

  Any project asks the broker for a machine. It gets the fastest free one that fits, or it is told to test locally.
- **Hermes shrinks after the elastic tier proves itself.** In the last 7 days it peaked at 29.5 GiB of 122.8 GiB, with the 3-cargo guard in place. Before that guard it ran out of memory at up to 170 GiB (owner). Its CPU sits near idle most of the time (median load 5.9 on 24 vCPUs) and saturates in bursts (p95 37, max 71). The bursts are local test runs. Hermes can shrink only as far as the local guard is held strict (section 7).
- **Temporary hosts.** A laptop or other spare machine runs the same `lab-test-agent`. It joins with an outbound call, offers some slots, and leaves when it is closed or drained. The broker treats its loss like any lost machine (4.12).
- **`terminus` stays walled off.** A small agent on `terminus`, `lab-test-agent`, runs as `vm-runner` without root and exposes four calls to the broker: list guests, health, reset, reset status. It runs no commands for callers and opens no new route into the host. Resets get faster and no longer need root (4.5).
- **Elastic on one Proxmox host mostly means memory.** A test VM that is destroyed when idle gives its memory back to the host. CPU is shared either way, and `trantor`'s 32 threads already run at a p95 load of 30. Moving codex tests from Hermes into Proxmox VMs does not add compute; it makes the use visible, capped and cleanable. New compute comes only from `terminus` (fast) or from outside (burst).
- **Leases:** a 90 s heartbeat reclaims a dead holder. A cap per kind of job, set at 1.5 × measured p99, catches a holder that hangs: 25 min for `cargo test`, 2.5 h only for a full `verify.sh`.
- **Warm starts.** A new elastic VM would build codex from cold (541 s for the root suite on Hermes). The VM template therefore carries a nightly warm build of `develop`'s dependencies, so a clone starts warm without network access to a cache.
- **Down means local.** No answer within 5 s: the client tests on its own box. Codex's 3-cargo guard on Hermes stays.

## 2. Today

### 2.1 Capacity (Prometheus, 7 days to 2026-12-10)

| Box | CPUs | Memory | Memory used, p95 / max | Load 5 min, p50 / p95 / max | Avg CPU busy |
|---|---:|---:|---|---|---:|
| `hermes` (VM 318 on `trantor`) | 24 | 122.8 GiB | 24.1 / 29.5 GiB | 5.9 / 37.3 / 70.8 | 28 % |
| `trantor` (Proxmox host) | 32 | 251.8 GiB | not queried | — / 30.3 / 37.2 | 39 % |
| `terminus` | 16 | 78 GiB | not scraped by Prometheus | — | — |

Prometheus keeps 1 week (`storageRetention` 1w) and has Hermes data only from 2026-12-06. The owner's report of running out of memory at up to 170 GiB, before the cargo guard, cannot be checked there. A codex run with 4 build jobs peaked at about 5 GiB on a guest (2026-12-01), so the old peaks came from many lanes and many jobs at once.

- Guest limit on `terminus`: all guests together at most 8 vCPUs / 32 GiB, the owner's limit ([terminus runbook](https://github.com/electricm0nk/trantor.lab/blob/main/docs/runbooks/terminus-kvm-host.md)).
- Speed: on 2026-12-01, both codex suites took 0.82 h on `test-01` (4 vCPU) against 1.80 h on Hermes (6 jobs). Over 5.7 days the median run took 83 s on a guest and 249 s on Hermes.
- `trantor` is a 2 × Xeon E5-2670 (2012). `terminus` is a Ryzen 7 5800X.

### 2.2 The codex test door

| Fact | Value |
|---|---|
| Door | `scripts/run_tests.sh [--clean] [--tree DIR] -- <cmd>`; `verify.sh` goes through it unless `--local` |
| Guests | `test-01` (`10.0.0.8:2222`) and `test-02` (`:2223`), 4 vCPU / 16 GiB each, codex gold image |
| Hold | a `mkdir` lock folder on Hermes. A dead holder's lock stays until someone removes it by hand. After 4 h it only prints a warning |
| Cargo guard | each cargo start on Hermes waits under `flock` for one of 3 slots. After 2,400 s it exits 75 (STC-46 E7.1, merged 2026-12-10) |
| Reset | `--clean` calls the guest's Semaphore webhook. Every agent reads the reset secret from Vault |
| Use | 849 runs: 528 on a guest, 321 (38 %) on Hermes. Busy time `test-01` 50.4 h (about 37 %), `test-02` 20.4 h (about 15 %) |
| Contention | 120 runs found both guests held. 91 of them were on 2026-12-05 and 2026-12-07 |

### 2.3 Problems the broker must remove

1. A dead holder keeps its machine until a person clears it.
2. No health view. 30 sends to a guest failed (2026-12-07 to 2026-12-10, mostly `test-02`), and the next run tried the same guest again.
3. State lives on one agent box. No other project or box can take part.
4. Every agent can reset a guest and must check for a running deploy itself.
5. 170 local runs set the guest list empty (mostly desktop and `src-tauri`). The reason is not known.
6. Demand comes in peaks. The guests are idle most of the day, yet whole days run short. Hermes is sized for the peaks, and the peaks saturate `trantor`.

## 3. Tiers and routing

| Tier | Machines | Speed | Count | Reset | Cost of a new machine |
|---|---|---|---|---|---|
| Fast | `terminus` KVM guests, any image | about 2× Hermes while the owner's own use is light; guests yield CPU to it | 3 fixed slots of 4 vCPU / 16 GiB (owner decision 2026-12-10; 2 today) | by `lab-test-agent` (today the Semaphore webhook: 41 to 50 s to SSH login) | none (fixed) |
| Elastic | Proxmox VMs, linked clones of a warm template | Hermes-class (Xeon E5) | 0 to N, inside a memory budget | destroy (they are disposable) | clone and boot, about 1–2 min (to be measured) |
| Temporary | a laptop or spare box running `lab-test-agent` | varies | what it offers, while it is joined | agent reset | none; it comes and goes |
| Burst (later) | rented machines elsewhere | varies | on demand | destroy | provider API, minutes, money |
| Local | the caller's own box | — | — | — | the fallback when nothing else answers |

**Routing:** the broker hands out the fastest free machine in the pools the request allows.

- A run that asks for `fast` (for example a full `verify.sh`, the long tail) may opt to wait up to a set time for a fast machine before it takes an elastic one.
- A short run takes whatever is free first.
- If nothing is free and the elastic tier has budget, the broker starts a new VM. If the caller will not wait, it answers "local" at once and the VM is ready for the next request. This is one of the policies the experiment compares.
- An elastic VM idle for 15 min is destroyed. `min_warm` (0 or 1) keeps that many clones running.

## 4. The design

### 4.1 Where things run

- **Broker: k3s** (owner decision, 2026-12-10). Policy, leases, routing and metrics live there. It holds no rights on any host. It calls provider APIs with a token each.
- **`terminus`: an agent next to the guests.** `lab-test-agent` is a small Python HTTP service, run by systemd as `vm-runner`. Its code is in this repository; `terminus.infra` installs it. It is the only way the broker touches `terminus`. The same agent runs on temporary hosts (4.12).

| Call | What it does |
|---|---|
| `GET /guests` | Each guest: running or not, SSH answering on its local port, free disk in its overlay, gold image id, reset in progress, deploy lock held |
| `POST /guests/<name>/reset` | Refused while the deploy lock is held or a reset runs. Otherwise: destroy the guest, recreate its overlay disk from the current gold image, boot it with its existing cloud-init seed, wait until SSH answers. Returns a job id |
| `GET /jobs/<id>` | Reset state and seconds taken |
| `GET /metrics` | Guest states, reset count and time, host CPU and memory as `vm-runner` sees them |

- No command runs on request, nothing is created or deleted beyond a guest's overlay, and the agent has no root and no shell for callers.
- ufw opens one port, to the k3s node addresses only. The guest SSH ports stay Hermes-only.
- `vm-runner`'s network fence is unchanged. The agent only answers connections and never opens one into the LAN.
- **Deploy collision becomes a lock, not a convention.** `provision-guests.yml` takes a `flock` on a file under `/run` for its whole run, and the agent refuses a reset while it is held. Today only convention keeps a reset from overlapping a deploy.
- **Proxmox** already has an API next to its resources. The broker uses a Proxmox API token limited to resource pool `test`. No agent is needed there.

### 4.2 Pieces

| Piece | What | Owner |
|---|---|---|
| `test-broker` | Python HTTP service, one replica, SQLite on a PVC | this repository |
| `pools.yml`, `machines.yml` | Pools: tier, image, labels, allowed projects, cap rules. Fixed machines and elastic budgets (max VMs, max GiB, max vCPU) | this repository; the owner approves changes |
| Providers | `terminus` (calls `lab-test-agent`); `proxmox` (Proxmox API: clone, start, health, destroy); `static-ssh` (health only); later `cloud` | inside the broker |
| `lab-test-agent` | Guest list, health and reset on a KVM host, as an unprivileged user: `terminus` (4.1) and temporary hosts (4.12) | this repository; installed on `terminus` by `Deploy terminus KVM host` from `terminus.infra` |
| Template builder | A nightly job: clone the Proxmox template, run the gold tools script plus a `cargo fetch` and a dependency build of codex `develop`, then convert it to the new template. The old template is kept until the next build succeeds | this repository, run by Semaphore |
| `lab-lease` | Single-file client for any project: lease, heartbeat, send the tree as a git bundle, run, stream output, release, return the exit code | this repository, installed on agent boxes |
| Codex client | `run_tests.sh` uses the API and keeps its lock-file path for when the broker is down | codex repo |

### 4.3 The lease cycle

```
client                                         broker
POST /lease {project, pools, prefer: fast, wait, kind, holder, host, pid, tree, cmd, clean}
                                      ──▶  fastest free healthy machine allowed; may start an elastic VM
  ◀── 200 {lease, machine, tier, ssh, heartbeat: 30, ttl: 90, cap}  or  409 {reason, starting: bool}
PUT /lease/<id>   every 30 s          ──▶  alive until now + 90 s
DELETE /lease/<id> {exit, seconds, slot_wait_s}  ──▶  machine free / reset / destroyed
```

- **Fencing.** A heartbeat or release on an ended lease gets 410, so an old holder cannot free a machine that has a new owner.
- **Expiry.** No heartbeat for 90 s, or past the cap: the machine becomes `dirty`. A fast machine is reset. An elastic machine is destroyed.

### 4.4 Lease length from the data

The heartbeat reclaims a dead holder within 90 s. The cap only answers "alive but hung". Guest runs from 2026-12-05 to 2026-12-10 (536 runs):

| Kind | Runs | p50 | p90 | p99 | Max | Cap |
|---|---:|---:|---:|---:|---:|---:|
| `cargo test …` | 334 | 96 s | 535 s | 951 s | 2,334 s | 25 min |
| desktop / npm | 30 | 78 s | 88 s | 97 s | 97 s | 10 min |
| build only | 5 | 191 s | 372 s | 372 s | 372 s | 15 min |
| `verify.sh` | 95 | 1,226 s | 6,911 s | 7,038 s | 7,602 s | 2.5 h |
| other | 72 | 5 s | 105 s | 2,343 s | 2,343 s | 25 min |

- **Rule:** cap = 1.5 × the p99 of the kind, with a 10-min floor. An unknown kind gets 25 min. The broker relearns the p99 daily, per kind and per tier, because elastic VMs run slower.
- All 15 runs over 1 h were full `verify.sh` runs, which run 53 stages one after another. If verify took one lease per stage group and preferred the same machine, every cap would fall under 40 min. Elastic VMs make this more worth doing: stage groups could run on several VMs at once. It is an experiment item.
- A holder gets a warning on its heartbeat at 80 % of the cap. It may extend once, by one cap, if it shows output in the last 5 min.

### 4.5 Health, reset, quarantine

- Health every 60 s and before each hand-out: SSH banner, free disk over 10 GB, and the pool's marker (for example `rustc --version`).
- The health probe logs in with the broker's own key and does not pin the guest's SSH host key: every reset gives the guest a new host key. The guests are reached only on the lab network, through the ports `terminus` forwards.
- A failed check or a reported sync failure sends a fast machine to `quarantine`, followed by one reset. An elastic machine is simply destroyed and replaced. A machine that is still bad after its reset stays out, and the broker raises an alert. The broker checks a quarantined machine again on every round and takes it back when the check passes, with no second reset; this also covers a reset whose job was lost when the broker restarted.
- The broker orders every reset and every destroy. On `terminus` the agent does the reset and enforces the deploy lock. The Semaphore reset templates and their webhook secret are retired once the agent is proven. The agent token and the Proxmox token are held only by the broker, and no reset secret stays on an agent box.
- An agent reset reuses the guest's cloud-init seed, so it needs no root and skips the playbook. Guest boot time dominates both paths; the agent saves the Semaphore queue and the playbook run. To be measured.

### 4.6 Proxmox elastic tier

- **Fence first.** `trantor` has one bridge, `vmbr0`, which is the LAN. Test VMs must not reach the LAN or tailnet. That means either Proxmox firewall rules per VM (deny RFC 1918, tailnet and link-local; allow DNS and internet) or a separate bridge or VLAN. Prove it from inside a VM before any use.
- **Budget:** the memory freed by shrinking Hermes. As a start, 4 VMs of 4 vCPU / 16 GiB, 64 GiB at most.
- **Addresses:** Proxmox test machines take their address from the LAN's DHCP server, whose pool is small (10.0.0.2 to 10.0.0.125). Their MACs are therefore fixed and the owner reserves one address for each: `02:54:42:00:00:01` (image build VM), `:02` (smoke run VM), `:11` to `:14` (broker clones 9100 to 9103). Clone ids are reused lowest-first so that the MACs repeat. A higher `max_vms` needs more reservations.
- **CPU share:** test VMs get a lower Proxmox `cpuunits` weight than k3s and the databases, so a test peak cannot starve services. Today Hermes's peaks reach the whole host.
- **Token:** a Proxmox API token for the broker with clone, power and destroy rights on resource pool `test` only.
- **Clone time** and **warm-template build time** are measured in the experiment.

### 4.7 Other projects and burst

- A project gets its own image from the library (4.11). It runs, for example, `lab-lease run --image fourdogs --kind unit -- go test ./...`.
- A small project may gain isolation and a clean machine rather than speed. The experiment measures this per project.
- Burst machines elsewhere use the same `static-ssh` or `cloud` provider with the same rules: no lab credentials, no LAN reach, created from an image, destroyed after use. Not before the elastic tier works.

### 4.8 Seeing it

- `/status` and `lab-lease status`: every machine with its tier, pool, state, holder, project, kind, lease age and cap. Elastic budget in use.
- `/metrics` per pool, tier and project: leases granted and refused; waits; lease length per kind; expiries; resets; clone and boot time; VMs alive; idle destroys; local fallbacks reported by clients; codex `slot_wait_s`.
- Alerts through Alertmanager to YouTrack: a machine in quarantine for over 15 min; broker down for over 15 min; a pool refusing over 25 % of its requests in a day.
- `terminus` itself should be scraped by Prometheus (node exporter) to see what the fast tier costs the host. It is not today.

### 4.9 Security

- Each project has its own bearer token (from Vault) and may lease only its own pools.
- Test machines hold no lab credentials and cannot reach the LAN. The broker never returns or logs a secret, a webhook address or a Semaphore task object.
- The broker has no SSH key at all. It learns health from the `terminus` agent and the Proxmox API, and clients report sync failures.
- Tokens: one per project (clients to broker), one for the broker to `lab-test-agent`, and one Proxmox API token. All are in Vault and reach the broker through ExternalSecrets.

### 4.10 Failure

| Failure | What happens |
|---|---|
| Broker down | Clients test locally (codex: under its cargo guard). This is why Hermes is not shrunk below what one local run needs |
| Broker restarts | Leases survive in SQLite. Clients re-attach with their lease id. On start, any elastic VM without a lease is destroyed |
| SQLite lost | Empty table. Fast machines are reset, and elastic VMs in pool `test` are destroyed. No backup: the machine list is in git |
| A provider is down (`lab-test-agent` or the Proxmox API) | Its machines go to `quarantine` or are dropped. The other tiers keep working |
| `lab-test-agent` down while guests run | The broker cannot hand out fast machines. Leases already held keep running, since clients reach guests by SSH directly |

### 4.11 The test image library

**One image per project.** Each holds what that project's tests need and nothing secret. What the projects need, from their CI files on 2026-12-10:

| Image | Tools, from the project's CI | Services the tests start | Warmed at build |
|---|---|---|---|
| `codex` | Rust 1.96.0, Node 22, Tauri libraries, sccache; mold to add | none | `cargo fetch` and a dependency build of `develop`; `npm ci`; the PCGen oracle |
| `tripbinder` | Rust stable (fmt, clippy), Flutter 3.47.5, Helm, Docker, Python 3 | Postgres 17 (`ghcr.io/electricm0nk/vacations-base/postgres:17`), MinIO (pinned GHCR mirror) | `cargo fetch` and a dependency build; `flutter pub get` and `build_runner`; service images pre-pulled |
| `fourdogs` (API `fourdogs-central`, UI `fourdogs-central-ui`, MCP `central-mcp-server`) | Go 1.25 (from `go.mod`), sqlc 1.30.0; Node 22 (Vite, Vitest, `tsc`); Python 3.12+ with `uv` and pytest; Docker | Postgres 16 | `go mod download`; `npm ci` for the UI; `uv sync` for the MCP server; service images pre-pulled |

**Where each image is defined.** The project's own repo holds a small `test-image/` folder: a tools script, pinned versions, and a warm-up step. Versions then move with the project, and the project's CI file and its test image can be checked against each other. This repository holds the library builder and the list of images: name, repo, branch, and which providers may boot it. The owner approves new images.

**How an image is built.** The builder works the way the codex gold image is built today:
1. A throwaway build VM boots from the Ubuntu 24.04 cloud image. It is fenced like a test machine.
2. It runs a shared base script (users, SSH, Docker, git, build tools), then the project's tools script at a pinned commit, then the warm-up step.
3. It powers off, and its disk is flattened into `<project>-<date>-<sha>.qcow2`.
4. The image is uploaded to the `vm-images` bucket, with its sha256 recorded in git.
5. Old images are kept until the new one passes a smoke run.

Builds run when a project's `test-image/` changes, and nightly to re-warm dependencies. An image that fails its build or its smoke run is not published, and the last good one stays in use.

**One file, both providers.**
- **Proxmox:** the qcow2 is imported as a template per image (VM IDs in a reserved range). Test VMs are linked clones of it.
- **`terminus`:** the agent keeps the library images on local disk. Its reset call takes an image name from the approved list (`POST /guests/<slot>/reset {"image": "tripbinder"}`), so a fast slot can boot any project's image. The broker decides which slot gets which image. The agent still takes no other input, and an image must already be on its local list.
- **One image everywhere (owner decision 2026-12-21):** a pool boots the same library image on `terminus` and on Proxmox, and the work user is `tester` on both. The `terminus` gold image of codex is retired. `terminus.infra` pins the file name and sha256 of the image its guests boot (`vars/vm-images.yml`), so a new build reaches `terminus` by a reviewed change there.
- The bucket is public-read on the LAN, so the rule "no secrets in an image" is enforced by the builder. After the build it checks the image for keys, tokens and `.env` files, and refuses to publish one that has any.

**On when needed, off when not.** Each image has a pool policy:

| Pool | `min_warm` | Idle shut-off | Where |
|---|---:|---|---|
| `codex` | 1 (busy every day) | 15 min | fast first, then elastic |
| `tripbinder`, `fourdogs` | 0 | 10 min | a free fast slot first, then elastic |

- A request for a pool with nothing warm starts a VM. With `wait`, the caller waits for it; without, it tests locally and the VM is ready for the next request.
- Idle shut-off destroys an elastic clone. It returns a `terminus` slot to blank, so no project's image holds a slot it is not using.
- A pool that is off costs only its template's disk.

**Closing a pool off.** Because the tools and dependencies are baked in, a pool can later be run with internet egress off: on `terminus` through the fence, on Proxmox through the VM firewall. A test that then needs a new crate or package fails, which tells the project to rebuild its image. This closes the open item "guests still have full internet egress" pool by pool. It is a choice per pool, not a default.

**`terminus` slots and the owner's own work.**
- The guests run at nice 10, and on 2026-12-01 the QEMU process was seen in `SCHED_IDLE`. They give way to the owner's work on CPU, so a fast slot is fast only while `terminus` is mostly idle.
- Memory does not give way. A running guest keeps its 16 GiB until it is shut off. Idle shut-off therefore matters as much on `terminus` as on Proxmox: a blank slot holds no memory.
- `lab-test-agent` reports host CPU busy (all users) with its health. When the owner's use is high, the broker sends long runs (full `verify.sh`) to the elastic tier instead, and measures the result per run.

**Codex desktop runs.** These may need their own image, or the `codex` image with the missing pieces added. That is one way to end the bypass in section 2.3, item 5.

### 4.12 Temporary hosts (a laptop)

A machine that is only sometimes available joins as a temporary host.

- **Software.** It runs `lab-test-agent` with KVM and libvirt in user mode, under an unprivileged user, as on `terminus`. It keeps copies of library images, fetched from `vm-images` and checked against the sha256 in git.
- **Joining.** The agent calls the broker (`POST /hosts`) with a host token from Vault and offers N slots of a stated size. It must then heartbeat every 30 s. Joining by an outbound call means the broker needs no route or rights into the laptop, which may sit behind NAT. It is reachable on the tailnet or the LAN.
- **Fence before joining.** The agent refuses to join until its own check passes: from a guest's user, a connection to a private, tailnet and link-local address is refused, and DNS and internet work. This is the same check `terminus` runs on each deploy.
- **Client path.** Clients reach a temporary host's guests by SSH on ports it forwards. A firewall rule on the laptop allows them from Hermes (and any other client box) only.
- **Leaving.**
  - `lab-test-agent drain`: no new leases; running leases finish; then it leaves.
  - Closing the lid or losing the network: the heartbeat stops. After 90 s the broker drops the host and ends its leases. Those clients see the SSH session fail and re-run elsewhere, the same as any broken machine.
- **Scoring.** The broker routes by measured speed per host and image, so a slow laptop is used last. Its runs count separately in the experiment.
- **Trust.** A temporary host is the owner's own machine, approved by name in `machines.yml` with its host token. An unknown host cannot join.

## 5. Answers to the card's questions

1. **Where:** k3s (decided). `terminus` exposes a narrow agent API (4.1).
2. **What:** machines in pools across three tiers. Codex's Hermes cargo slots stay local and report to the broker.
3. **Hold and give back:** 90 s heartbeat, a cap per kind from measured p99, fencing by lease id.
4. **Reset between holders:** fast machines keep their build cache and are reset on `clean`, on expiry, on a failed check or on low disk. Elastic machines are destroyed instead of reset.
5. **Elsewhere:** Proxmox elastic first, then burst.
6. **Agent side:** codex changes `run_tests.sh` only; other projects add one `lab-lease run` line.
7. **Seeing it:** 4.8.

## 6. Build order after a yes

Each step is useful on its own and is proven before the next starts.

1. **`lab-test-agent`** in this repository, installed by `terminus.infra`: list, health, reset of the existing codex guests, the deploy lock in `provision-guests.yml`, metrics, and Prometheus scraping `terminus`. Prove that a reset gives a new host key and a clean disk.
2. **Broker core** on k3s: leases, heartbeat, caps, fencing, the `terminus` provider, `/status`, `/metrics`, and tests (expiry, fencing, quarantine, a reset refused while the deploy lock is held).
3. **Shadow week.** Codex's `run_tests.sh` asks the broker and logs what it would have got, but still uses its lock files. Compare the two.
4. **Codex cut-over.** `run_tests.sh` uses leases. The Semaphore reset templates and the webhook secret are retired.
5. **Image library builder** and the `codex` image from codex's `test-image/` folder. It replaces the gold image on `terminus`.
6. **Proxmox elastic tier.** Prove the fence from inside a VM. Then the template import, linked clones and idle shut-off for the `codex` pool.
7. **`lab-lease`** and the `tripbinder` and `fourdogs` images.
8. **Temporary host:** `lab-test-agent` join, drain and leave on a laptop, with the fence check.
9. **Hermes shrink**, steps 2 to 4 of section 7, each when its data is in.
10. **Experiment review** (section 8) and lab docs: runbook, `services.md`, `vault-paths.md`, `connection-strings.md`, `source-of-truth-map.md`.

## 7. Shrinking Hermes

Hermes ran out of memory at up to 170 GiB before the cargo guard (owner). Its 29.5 GiB peak in the last week is the guard at work, not the lanes' natural size. So a smaller Hermes is safe only if very little testing still runs on it, and only through the guard. Steps, each after the data supports it (the hardware page warns against resizing Hermes from a utilization summary alone):

1. Broker and elastic tier live. Codex local fallback under 10 % of runs for 2 weeks.
2. Make the local fallback small and strict:
   - `RUN_TESTS_MAX_CARGO` from 3 to 1;
   - cap build jobs for a local run (`CARGO_BUILD_JOBS`, for example 6);
   - add a Prometheus alert at 80 % memory on Hermes.
   Find and close the bypass of 170 runs with an empty guest list. Any cargo that does not go through the door is outside the guard.
3. Resize Hermes in Proxmox to 12 vCPU / 64 GiB. Watch the memory peak and agent behaviour for 2 weeks.
4. Then 8 vCPU / 48 GiB if the memory peak stays under 32 GiB. Go lower only with more data.

Each step frees allocation on `trantor`. At step 4 that is about 75 GiB and 16 vCPUs. The elastic budget (4.6, 64 GiB) comes out of it, and the rest returns to the host.

## 8. The experiment

Baseline, codex, 2026-12-05 to 2026-12-10: 38 % of runs local; 120 local because all guests were held; 30 failed sends; every dead holder cleared by hand; Hermes allocated 24 vCPU / about 123 GiB for a 29.5 GiB peak.

After 4 weeks the broker stays if:
- runs lost to a stuck or broken machine are near zero;
- local fallback is under 10 %;
- Hermes has reached at least step 3 of section 7;
- at least one project other than codex uses it.

Measured along the way:
- elastic clone time, and whether the warm template keeps a first run near a fast-tier run;
- the starting policy: start a VM on a miss, or keep 1 warm;
- per-stage verify leases against one long lease.

It is removed if clients spend more time on the broker (lease, start, heartbeat, broker-down fallbacks) than it saves.

## 9. Decisions for the owner

1. `lab-test-agent` as in 4.1: run as `vm-runner`, four calls, one port open to the k3s nodes, Semaphore reset templates retired after it is proven. Yes?
2. Leases: a 90 s heartbeat, and a cap of 1.5 × p99 per kind and tier, learned daily. Yes?
3. Should the broker make all resets, holding all reset secrets and the Proxmox token?
4. Elastic tier: budget of 4 VMs × 4 vCPU / 16 GiB? Fence by per-VM firewall on `vmbr0`, or a separate bridge or VLAN?
5. The Hermes shrink steps and targets in section 7 (64 GiB, then 48 GiB)?
6. ~~Fast tier slot count~~ Decided 2026-12-10: 3 slots of 4 vCPU / 16 GiB on `terminus` (48 GiB at most, and only while slots are running), with idle shut-off.
7. Image library (4.11): each project's repo owns its `test-image/` definition, and this repository owns the builder and the list. Order: `codex` first, then `tripbinder` and `fourdogs`?
8. Temporary hosts (4.12): join by outbound call with a per-host token, fence self-check before joining, drain on request. Is that right?

Answered on 2026-12-10: 3 `terminus` slots of 4 vCPU / 16 GiB. `fourdogs` = `fourdogs-central`, `fourdogs-central-ui` and `central-mcp-server`. `terminus` fast slots may boot any image. The guests yield to the owner's work on `terminus`.

## 10. Open items

- Why 30 sends to `test-02` failed, and why 170 local runs set the guest list empty, was not investigated.
- The `trantor` VM list and the Proxmox config of Hermes were not re-read. [Hardware](https://github.com/electricm0nk/trantor.lab/blob/main/docs/architecture/hardware.md) says Hermes has 12 vCPU and 150,000 MiB. Inside the guest, node exporter reports 24 CPUs and 122.8 GiB. The difference is not explained.
- `terminus` is not scraped by Prometheus, and its start at boot is unproven: it has not been restarted since 2026-12-01.
- Prometheus keeps 1 week, too short to size Hermes from history. The 170 GiB events are known only from the owner.
- An agent reset that reuses the cloud-init seed must be shown to give a new SSH host key and a clean disk, as the playbook reset does. Not tested.
- The `*.trantor.internal` ingress certificate has expired (ENG-29).
- Clone time, warm-template build time and Xeon-versus-Ryzen speed per run kind are estimates until measured.
- The broker on k3s reaches `terminus` from pod traffic leaving the node addresses. Which source addresses ufw must allow depends on the cluster's egress and was not checked.
- What `vacations-base/postgres:17` adds to stock Postgres was not read. Pre-pulling a GHCR image in the build VM may need a pull token, which must not stay in the image.
- **Codex slot size (16 GiB).** Evidence on 2026-12-10:
  - One full trial on 2026-12-01 (4 build jobs, both suites) peaked at about 5 GiB with no swap use.
  - Both guests were reset about an hour before this check, so their counters cover only that hour. Neither had an OOM kill or memory stall (PSI near 0), and neither has swap.
  - `test-01` already used 37 of 77 GB of disk for 7 lane build folders. Disk, not memory, is the nearer limit.

  `lab-test-agent` should report peak memory and disk per guest, so slot size is set from data.
- Whether tripbinder's and fourdogs's test suites gain from a remote machine at all, or only from isolation, is unmeasured.
- The run kinds in 4.4 were sorted by command text.

## Navigation

- [Lab research index (trantor.lab)](https://github.com/electricm0nk/trantor.lab/blob/main/docs/research/README.md)
- [terminus KVM host](https://github.com/electricm0nk/trantor.lab/blob/main/docs/runbooks/terminus-kvm-host.md)
- [Hardware](https://github.com/electricm0nk/trantor.lab/blob/main/docs/architecture/hardware.md)
- [Network](https://github.com/electricm0nk/trantor.lab/blob/main/docs/architecture/network.md)
- [Agent Vault access](https://github.com/electricm0nk/trantor.lab/blob/main/docs/runbooks/agent-vault-access.md)
