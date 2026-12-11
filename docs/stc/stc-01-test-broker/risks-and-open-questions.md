---
title: STC-01 — Risks and open questions
bundle_id: STC-01
artifact_type: risks-and-open-questions
date: 2026-12-11
---

# STC-01 — Risks and open questions

## Self-healable (the cycle fixes it and carries on)

- Dirty tree, single-token audit hit, lint failure, a broken test setup unrelated to the criterion.
- A merge conflict on `progress.md` (re-fetch and re-apply, `workflow-instruction.md` §5).
- A YouTrack call that fails once (retry once; log a retro `note` with tag `youtrack` either way).
- A GitHub Actions run that fails for a runner or network reason (re-run once, record it).

## Not self-healable (record in `progress.md` and on the card; under unattended mode the orchestrator moves on)

- **Root Vault token in the owner's desktop shell.** The `terminus` desktop session has `VAULT_TOKEN` set to a root
  token. Agents must not use it (trantor.lab agent-vault-access runbook). Every Vault and YouTrack call runs on Hermes
  with the AppRole. A cycle that finds itself holding the root token stops that step and records it.
- **No Proxmox SSH from agents.** Agents have no key Proxmox accepts, and relaying through Hermes was refused by the
  session's permission check. Proxmox changes come only from the owner's scripts and the API token; anything needing
  the host shell is an owner step.
- **Datacenter firewall is off (expected; unverified).** `ops/owner/proxmox-test-pool.sh` reports it but does not turn
  it on. Until the owner turns it on, `test-fence` does nothing and E6.1's proof must fail; E6.1 prepares a rule set
  that keeps host access and waits on the owner. E6.3, E7 and every elastic use wait behind it.
- **k3s egress source addresses unknown.** The agent's ufw rule must allow the addresses broker pods leave from. E2.3
  finds them (for example from a pod's view of `terminus`) before writing the rule; guessing the node list is not enough.
- **Codex runs its own STC flow.** Codex bundles work on `tranche-N` branches into `develop`. E5.1, E5.3, E7.2 and E10.1
  touch `scripts/run_tests.sh`, `scripts/compile-cache.sh` and `test-image/` there; a cycle checks open codex PRs for the
  same files first and records any overlap instead of rebasing over another bundle's work.
- **Owner merges outside this repo.** `terminus.infra` and codex PRs wait for the owner (D-4); the bundle cannot pass
  E2.3, E3.1, E4.4, E5.x, E7.2 without them. Reachable work continues meanwhile (`epic-breakdown.md`, "Ready at launch").
- **Hermes resize needs a reboot**, not before about 2026-12-18 (D-8).
- **Expired `*.trantor.internal` certificate (ENG-29).** The broker's ingress may inherit it. E4.4 records what clients
  must do (likely plain in-cluster or LAN HTTP with a token) rather than fixing ENG-29.

## Open questions (owner; provisional answers in `decisions.md`)

1. D-1 item 4: per-VM firewall rather than a bridge or VLAN.
2. D-2: calendar scope stays in STC-01.
3. D-3: blank slot by reset with a null image.
4. D-4: do `tripbinder` and `fourdogs` take their `test-image/` changes through their own flows?
5. D-5: version scheme.

## Override flags

None. No chassis rule is overridden. The bundle runs without a project overlay (chassis: single in-flight bundle);
project values live in `decisions.md` and `workflow-instruction.md`.

## Cross-bundle file-touch partitions

- Codex: only `scripts/run_tests.sh`, `scripts/compile-cache.sh`, `test-image/` and their tests.
- `terminus.infra`: only `platforms/terminus/ansible/` (agent role, `provision-guests.yml`, slot vars),
  `platforms/k3s/argocd/apps/test-broker.yaml`, `platforms/k3s/manifests/test-broker/`, and the Prometheus rules and
  scrape config for `terminus`, Hermes and the broker.
- `trantor.lab`: the runbook and reference pages named in E3.1, E5.4 and E11.1.
