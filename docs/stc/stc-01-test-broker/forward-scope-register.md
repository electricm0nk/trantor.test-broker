---
title: STC-01 — Forward-scope register
bundle_id: STC-01
artifact_type: forward-scope-register
date: 2026-12-11
---

# STC-01 — Forward-scope register

STC-01 is the first bundle of `trantor.test-broker`; there is no predecessor. Its committed scope comes from the
YouTrack intake tag `test-broker-intake` and the design, `docs/design.md`.

## Committed

All 14 intake cards, read 2026-12-11 (TB-1 to TB-14). Their mapping to criteria is in `scope-draft.md` §2. TB-1 is the
launch gate, answered provisionally in `decisions.md` D-1 to D-5.

## Structurally implied

- A repo skeleton with CI, config schemas and the retro tool (E1.1). The design names the pieces but not the repo layout.
- A way to leave a fast slot blank for idle shut-off (D-3). The design asks for it without naming the call.
- The builder needs the Proxmox fence before its first build (E7.1 after E6.1), because a build VM is fenced like a test machine.

## Candidates (design §10 open items; the owner curates)

| Item | Where it lands now |
|---|---|
| Why 30 sends to `test-02` failed | in scope: E1.2 |
| Why 170 runs set the guest list empty | in scope: E1.3 |
| Hermes Proxmox config (12 vCPU / 150,000 MiB) against node exporter (24 CPUs / 122.8 GiB) | E10.2 reads both before the resize |
| `terminus` not scraped; boot start unproven | scrape in E2.3; boot start not in scope (a `terminus` reboot is the owner's) |
| Prometheus keeps 1 week | candidate: longer retention for Hermes sizing; not in scope, E10 queries within 14-day windows via the broker's own metrics |
| Agent reset gives a new host key and clean disk | in scope: E2.4 |
| Expired `*.trantor.internal` certificate (ENG-29) | not in scope; E4.4 uses whatever ingress pattern `terminus.infra` uses today |
| Clone time, template build time, Xeon vs Ryzen per kind | in scope: E6.3, E7.1, E11.2 |
| k3s pod egress source addresses for the agent's ufw rule | in scope: E2.3 must find them |
| `vacations-base/postgres:17` and GHCR pull tokens in the build VM | in scope: E8.2 |
| Codex slot size (16 GiB) from data | in scope: agent metrics E2.1, measured in E3.2 and E11.2 |
| Whether tripbinder and fourdogs gain speed or only isolation | in scope: E8.2, E8.3, E11.2 |
| Codex desktop runs need their own image | candidate: decided from E1.3 findings |
| Per-stage `verify.sh` leases | candidate: measured in E11.2 if time allows; not a closure criterion |

## Excluded from this scope

- **Burst tier** (rented machines elsewhere, design §3 "later"; §4.7 "not before the elastic tier works").
- **Closing a pool's internet egress** (design §4.11), a per-pool choice for later.
- Renaming the `terminus.*` repos to `trantor.*` (owner, 2026-12-11: "a problem for later").
