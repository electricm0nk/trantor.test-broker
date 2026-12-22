# trantor.test-broker

A lab-wide broker that hands out test machines to any project in the trantor lab, through short leases.

**Status (2026-12-22): in service** for `codex` and `tripbinder`. Code lives on branch `stc-01-test-broker`; `main`
holds the design and the owner scripts. Work is tracked in YouTrack project `TB`.

![Test machine broker: architecture and workflows](docs/images/test-broker-architecture.png)

*Overview picture generated with ChatGPT (Codex CLI) on 2026-12-22. The design and the lab documentation are the
authority when the picture and the text differ.*

## Where to read

| You want | Read |
|---|---|
| The design of record | [docs/design.md](docs/design.md) (also YouTrack article TB-A-1) |
| How it is set up in the lab: components, diagrams, fences, secrets, open items | `trantor.lab` [docs/architecture/test-broker.md](https://github.com/electricm0nk/trantor.lab/blob/main/docs/architecture/test-broker.md) |
| How to use and operate it | `trantor.lab` [docs/runbooks/test-broker.md](https://github.com/electricm0nk/trantor.lab/blob/main/docs/runbooks/test-broker.md) |
| How tests, thin CI runners and releases fit together | `trantor.lab` [docs/runbooks/cicd.md](https://github.com/electricm0nk/trantor.lab/blob/main/docs/runbooks/cicd.md) |
| The image contract for a project (`test-image/`) | [builder/README.md](https://github.com/electricm0nk/trantor.test-broker/blob/stc-01-test-broker/builder/README.md) (branch `stc-01-test-broker`) |
| Rules for agents working here | [AGENTS.md](AGENTS.md) |

Lab-wide documentation lives in `trantor.lab`; this repository links to it and does not copy it.

## Quick use

```text
export LAB_LEASE_URL=https://test-broker.trantor.internal        # from the LAN (Hermes)
export LAB_LEASE_URL=http://test-broker.test-broker.svc:8080     # from a pod in k3s
export LAB_LEASE_TOKEN=...   # Vault mount hermes, path test-broker/clients, field <project>. Never print it.

python3 lease/lab_lease.py run --image <project> --kind <kind> --wait 420 --no-local -- bash -lc '<one script>'
python3 lease/lab_lease.py status
```

The committed `HEAD` of your checkout is sent to the machine and the command runs there as user `tester`. Exit 75
means no machine was granted and nothing ran (`--no-local`).

## What lives here

| Piece | Path | What |
|---|---|---|
| `test-broker` | `broker/` | Leases, heartbeat, caps, routing, health, metrics. Runs on k3s (namespace `test-broker`) |
| Providers | `broker/providers/` | `terminus` (through `lab-test-agent`) and `proxmox` (API: clone, start, destroy) |
| `lab-test-agent` | `agent/` | A narrow API next to the guests on a KVM host. Installed on `terminus` by `terminus.infra` |
| `lab-lease` | `lease/lab_lease.py` | Single-file client any project uses to lease a machine and run one command |
| Image builder | `builder/` | Builds each project's test image from that project's `test-image/` folder; secret scan and smoke run before publish |
| Config | `config/pools.yml`, `machines.yml`, `images.yml` | Pools, fixed machines, elastic budget, the approved images and their pins; the owner approves changes |
| Owner scripts | `ops/owner/` | Proxmox pool, role, firewall and fence proof; Vault tokens |
| Semaphore job | `ops/semaphore/` | The image build as a Semaphore task |

## Release

A push to `stc-01-test-broker` that touches `broker/**`, `config/**`, `Dockerfile` or `pyproject.toml` builds
`ghcr.io/electricm0nk/test-broker:0.1.<run>` and promotes it through `terminus.infra`, Temporal and ArgoCD. Other
paths do not release.

## Tests

```text
uv run --with 'pytest>=8' --with pyyaml==6.0.2 --with 'ruff>=0.6' sh -c 'ruff check . && pytest -q && python -m config.check config'
```
