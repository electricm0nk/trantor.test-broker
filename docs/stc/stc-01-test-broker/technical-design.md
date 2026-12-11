---
title: STC-01 — Technical design
bundle_id: STC-01
artifact_type: technical-design
date: 2026-12-11
---

# STC-01 — Technical design

The full design is `docs/design.md`. This file fixes the surfaces cycles build against. Where they disagree, this file
records the bundle's binding choice and names the decision.

## Repo layout (E1.1)

```
broker/            test-broker service (k3s): api.py, auth.py, leases.py, store.py, routing.py, health.py,
                   hosts.py, metrics.py, providers/{__init__,terminus,proxmox}.py
agent/             lab-test-agent (terminus, temporary hosts): api.py, guests.py, reset.py, jobs.py, join.py, metrics.py
lease/lab_lease.py single-file client, installable on agent boxes by copying one file
builder/           image library builder (run by Semaphore)
config/            pools.yml, machines.yml, images.yml and their schema check
tests/             broker/, agent/, lease/, builder/; fakes for libvirt, the agent and the Proxmox API live only here
tools/retro.py     retro event log
ops/owner/         scripts the owner runs (credentials, permissions)
```

Python 3.12, standard library first. One HTTP framework for broker and agent (E1.1 picks it and records it as D-1.1-1;
prefer the standard library `http.server` with `ThreadingHTTPServer` unless a test shows it insufficient). SQLite via
the standard `sqlite3` module.

## `lab-test-agent` API (E2.1, E2.2, E9.1)

All calls need `Authorization: Bearer <token>`; the token is Vault `hermes/test-broker/agent`, field `token`. The agent
runs as `vm-runner`, never as root, and runs no command a caller sends.

| Call | Request | Response |
|---|---|---|
| `GET /guests` | — | `[{slot, running, ssh_ok, overlay_free_gb, image, reset_running, deploy_lock}]` |
| `POST /guests/<slot>/reset` | `{"image": "<name>"}` or `{"image": null}` (D-3: power off, leave blank) | `202 {job}`; `409` deploy lock held or reset running; `400` image not on the local approved list; `404` unknown slot |
| `GET /jobs/<id>` | — | `{state: running\|done\|failed, seconds, error?}` |
| `GET /metrics` | — | Prometheus text: guest state, reset count and seconds, host CPU busy (all users), peak memory and disk per guest |

Join mode (temporary hosts, E9.1): `lab-test-agent join --broker <url> --slots N --size 4x16` calls the broker's
`POST /hosts` outbound with its host token, heartbeats `PUT /hosts/<name>` every 30 s, and refuses to start unless the
fence self-check passes. `lab-test-agent drain` stops new leases, waits for running ones, then `DELETE /hosts/<name>`.

Deploy lock: `provision-guests.yml` holds `flock` on `/run/terminus-guests/deploy.lock` for its whole run (path fixed
by E2.3); the agent tries a non-blocking `flock` on the same file and refuses a reset if it cannot get it.

## Broker API (E4.2, E9.2)

Per-project bearer tokens from Vault `hermes/test-broker/clients` (fields `codex`, `tripbinder`, `fourdogs`). A
project may lease only pools that `pools.yml` lists for it.

| Call | Request | Response |
|---|---|---|
| `POST /lease` | `{project, pools, prefer, wait, kind, holder, host, pid, tree, cmd, clean}` | `200 {lease, machine, tier, ssh: {host, port, user}, heartbeat: 30, ttl: 90, cap}` or `409 {reason, starting}` |
| `PUT /lease/<id>` | `{output_at?}` | `200 {expires, warn?}`; `410` ended (fencing) |
| `DELETE /lease/<id>` | `{exit, seconds, slot_wait_s, sync_failed?}` | `200`; `410` ended |
| `POST /lease/<id>/extend` | — | `200 {cap}` once, only with output in the last 5 min; else `409` |
| `GET /status` | — | machines with tier, pool, state, holder, project, kind, lease age, cap; elastic budget in use |
| `GET /metrics` | — | per pool, tier and project: grants, refusals, waits, lease seconds per kind, expiries, resets, clone and boot seconds, VMs alive, idle destroys, client-reported local fallbacks, `slot_wait_s` |
| `POST /hosts`, `PUT /hosts/<name>`, `DELETE /hosts/<name>` | host token, slots, size | temporary-host registry (E9.2) |

The broker never returns or logs a token, a webhook address or a Semaphore task object.

## Machine state machine (E4.1, E4.3)

```
free ──lease──▶ leased ──release / expiry / cap──▶ dirty
dirty ──(fast) reset──▶ resetting ──▶ checking ──ok──▶ free
dirty ──(elastic) destroy──▶ (gone)
checking ──fail──▶ quarantine ──one reset──▶ checking ──fail again──▶ quarantine (stays out; alert)
free ──idle 15 min (10 for tripbinder/fourdogs)──▶ blank (fast: reset image null) / destroyed (elastic)
```

- Expiry: no heartbeat for 90 s. Cap: 1.5 × p99 of the kind and tier, floor 10 min, unknown kind 25 min; seed values
  from design §4.4 (25 min `cargo test`, 10 min desktop/npm, 15 min build only, 2.5 h `verify.sh`, 25 min other).
- Fencing: the lease id is the fence; any call on an ended lease gets 410.
- Restart: leases are in SQLite; on start, elastic VMs in pool `test` with no lease are destroyed.

## Providers (E4.3, E6.2)

```python
class Provider:                      # broker/providers/__init__.py
    def machines(self) -> list[Machine]: ...
    def health(self, m: Machine) -> Health: ...
    def reset(self, m: Machine, image: str | None) -> Job: ...   # fast slots
    def create(self, pool: Pool) -> Machine: ...                  # elastic only
    def destroy(self, m: Machine) -> None: ...                    # elastic only
```

- `terminus`: calls `lab-test-agent`; `create`/`destroy` not supported.
- `proxmox`: Proxmox API with token `test-broker@pve!broker` (Vault `hermes/test-broker/proxmox`, fields `token_id`,
  `token_secret`, `api_url`, `pool`, `storage`, `bridge`); linked clone from the pool's template into pool `test`,
  firewall group `test-fence` attached, `cpuunits` lower than service VMs; budget from `pools.yml`.
- `static-ssh`: health only (not built in STC-01 beyond the interface).

## Config schemas (E1.1)

```yaml
# config/pools.yml
pools:
  codex:      {image: codex,      projects: [codex],      tiers: [fast, elastic], min_warm: 1, idle_min: 15, marker: "rustc --version"}
  tripbinder: {image: tripbinder, projects: [tripbinder], tiers: [fast, elastic], min_warm: 0, idle_min: 10, marker: "flutter --version"}
  fourdogs:   {image: fourdogs,   projects: [fourdogs],   tiers: [fast, elastic], min_warm: 0, idle_min: 10, marker: "go version"}
elastic_budget: {max_vms: 4, max_gib: 64, max_vcpu: 16}
kinds: {cargo-test: 1500, desktop-npm: 600, build: 900, verify: 9000, other: 1500}   # seed caps in seconds
```

```yaml
# config/machines.yml
fast:
  - {name: test-01, host: 10.0.0.8, ssh_port: 2222, slot: test-01, vcpu: 4, gib: 16}
  - {name: test-02, host: 10.0.0.8, ssh_port: 2223, slot: test-02, vcpu: 4, gib: 16}
  # test-03 (port 2224) added by E3.1
temporary_hosts: []   # by name, with the Vault field of its host token
```

```yaml
# config/images.yml (written by the builder)
images:
  codex: {file: <project>-<date>-<sha>.qcow2, sha256: <hex>, repo: electricm0nk/codex, branch: develop, providers: [terminus, proxmox]}
```

The `<...>` values in `images.yml` are filled by E7.1/E7.3 builds, not at authoring time.

The `test-image/` folder contract each project repo provides (file names, what each script does, pinned-version rules,
who runs what as which user, how a project's CI checks it) and the builder pipeline are specified in `builder/README.md`;
that file is the contract E7.2, E8.2 and E8.3 author against. Entry fields beyond the above: `commits`, `built`,
`previous {file, sha256}` (last good build), optional `extra_repos` and `scan_allow`.

## Clients

- `lease/lab_lease.py` (E8.1): `lab-lease run --image <pool> --kind <kind> -- <cmd>` and `lab-lease status`; 5 s
  timeout to the broker, then local.
- Codex `scripts/run_tests.sh` (E5.1, E5.3): shadow mode first, then leases; locks remain only as the broker-down path.
