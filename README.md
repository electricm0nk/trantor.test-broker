# trantor.test-broker

A lab-wide broker that hands out test machines to any project in the trantor lab, through short leases.

**Status:** design only; nothing is built. The owner's open decisions are in YouTrack TB-1.

- Design: [docs/design.md](docs/design.md) (also YouTrack article TB-A-1)
- Work: YouTrack project `TB` "test-broker", cards TB-1 to TB-14, tag `test-broker-intake`
- Origin: YouTrack ENG-44

## What will live here

| Piece | What |
|---|---|
| `test-broker` | The broker: leases, heartbeat, caps, routing, metrics. Runs on k3s |
| `lab-test-agent` | A narrow API next to the guests on a KVM host (`terminus`, temporary hosts). Installed on `terminus` by `terminus.infra` |
| `lab-lease` | Single-file client any project uses to lease a machine and run its tests |
| Image builder | Builds each project's test image from that project's `test-image/` folder |
| `pools.yml`, `machines.yml` | Pools, machines and elastic budgets; the owner approves changes |

Cross-lab context (hardware, network, the `terminus` runbook) stays in `trantor.lab`.
