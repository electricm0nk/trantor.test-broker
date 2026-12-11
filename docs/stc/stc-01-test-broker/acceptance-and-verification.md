---
title: STC-01 — Acceptance and verification
bundle_id: STC-01
artifact_type: acceptance-and-verification
date: 2026-12-11
---

# STC-01 — Acceptance and verification

A criterion is `complete` only when its verification command has run at the cycle's final SHA and its output is in the receipt (`artifacts/epic_<n>/<cycle-id>_cycle_receipt.md`). Every cycle also passes the three audits in `workflow-instruction.md` §6.

## Closure gates

1. All 36 criteria `complete`; every work card under TB-15 is `Done`.
2. Retrospective written and cited (`references/README.md`).
3. Worktrees and branches of this bundle swept.
4. `stc-01-test-broker` merged into `main` (pre-approved by the owner 2026-12-11).
5. `release-notes.md` generated.

## Per-criterion map

| Cycle | Card | Verification | Receipt |
|---|---|---|---|
| E1.1 | TB-16 | `pip install -e '.[dev]' && pytest -q && ruff check .`; `gh run list -b stc-01-test-broker -L 1` shows success | `artifacts/epic_1/E1.1_cycle_receipt.md` |
| E1.2 | TB-17 | `ls artifacts/epic_1/` shows the findings note; secrets audit grep (workflow-instruction §6) on it returns nothing | `artifacts/epic_1/E1.2_cycle_receipt.md` |
| E1.3 | TB-18 | findings note's per-cause counts sum to 170 (a one-line `awk` sum in the receipt) | `artifacts/epic_1/E1.3_cycle_receipt.md` |
| E2.1 | TB-19 | `pytest -q tests/agent`; `curl -s -o /dev/null -w '%{http_code}' localhost:<port>/guests` without token gives 401 in a test | `artifacts/epic_2/E2.1_cycle_receipt.md` |
| E2.2 | TB-20 | `pytest -q tests/agent -k 'reset or job or lock or blank'` | `artifacts/epic_2/E2.2_cycle_receipt.md` |
| E2.3 | TB-21 | `gh pr view <n> -R electricm0nk/terminus.infra --json state,statusCheckRollup`; `ansible-playbook --syntax-check` on the changed playbook | `artifacts/epic_2/E2.3_cycle_receipt.md` |
| E2.4 | TB-22 | from Hermes: `ssh-keyscan -p 2222 10.0.0.8` before/after; `curl` reset during a held lock returns 409; Prometheus `up{instance=~"10.0.0.8.*"}` | `artifacts/epic_2/E2.4_cycle_receipt.md` |
| E3.1 | TB-23 | `gh pr view` on the terminus.infra PR; `python3 scripts/validate_docs.py` in trantor.lab | `artifacts/epic_3/E3.1_cycle_receipt.md` |
| E3.2 | TB-24 | agent `GET /guests` shows 3 slots; `ps -o rss` on the host for a blank slot shows no QEMU process | `artifacts/epic_3/E3.2_cycle_receipt.md` |
| E4.1 | TB-25 | `pytest -q tests/broker -k 'lease or fence or expiry or cap or p99'` | `artifacts/epic_4/E4.1_cycle_receipt.md` |
| E4.2 | TB-26 | `pytest -q tests/broker -k 'api or auth or restart or log'` | `artifacts/epic_4/E4.2_cycle_receipt.md` |
| E4.3 | TB-27 | `pytest -q tests/broker -k 'provider or health or quarantine or routing or idle'` | `artifacts/epic_4/E4.3_cycle_receipt.md` |
| E4.4 | TB-28 | `gh run list -w release` success; `docker manifest inspect ghcr.io/electricm0nk/test-broker:0.1.<run>`; terminus.infra PR checks green | `artifacts/epic_4/E4.4_cycle_receipt.md` |
| E4.5 | TB-29 | from Hermes: `lab-lease status`; `curl` lease/heartbeat/release; late heartbeat 410 | `artifacts/epic_4/E4.5_cycle_receipt.md` |
| E5.1 | TB-30 | codex door tests at the PR head; broker-down run unchanged (log diff in receipt) | `artifacts/epic_5/E5.1_cycle_receipt.md` |
| E5.2 | TB-31 | report's per-class counts sum to the window total | `artifacts/epic_5/E5.2_cycle_receipt.md` |
| E5.3 | TB-32 | codex door tests; broker-down run falls back within 5 s (timed) | `artifacts/epic_5/E5.3_cycle_receipt.md` |
| E5.4 | TB-33 | `git grep -n guest-reset origin/develop` in codex returns nothing | `artifacts/epic_5/E5.4_cycle_receipt.md` |
| E6.1 | TB-34 | from inside the clone: `nc -zw3` to a 10/8, 172.16/12, 192.168/16, 100.64/10 and 169.254/16 address fails; `getent hosts github.com` and `curl -sI https://github.com` succeed | `artifacts/epic_6/E6.1_cycle_receipt.md` |
| E6.2 | TB-35 | `pytest -q tests/broker -k proxmox` | `artifacts/epic_6/E6.2_cycle_receipt.md` |
| E6.3 | TB-36 | broker `/metrics` clone timings; `cargo test` wall times from both tiers | `artifacts/epic_6/E6.3_cycle_receipt.md` |
| E7.1 | TB-37 | `pytest -q tests/builder`; a planted-secret build is refused | `artifacts/epic_7/E7.1_cycle_receipt.md` |
| E7.2 | TB-38 | codex PR checks green; tools script versions match codex CI (`grep` both) | `artifacts/epic_7/E7.2_cycle_receipt.md` |
| E7.3 | TB-39 | `sha256sum` of the image equals `config/images.yml`; smoke run exit 0 on both providers | `artifacts/epic_7/E7.3_cycle_receipt.md` |
| E8.1 | TB-40 | `pytest -q tests/lease` | `artifacts/epic_8/E8.1_cycle_receipt.md` |
| E8.2 | TB-41 | `lab-lease run --image tripbinder -- <test cmd>` exit 0; local time beside it | `artifacts/epic_8/E8.2_cycle_receipt.md` |
| E8.3 | TB-42 | `lab-lease run --image fourdogs` exit 0 for each of the three repos | `artifacts/epic_8/E8.3_cycle_receipt.md` |
| E9.1 | TB-43 | `pytest -q tests/agent -k 'join or drain or fence'` | `artifacts/epic_9/E9.1_cycle_receipt.md` |
| E9.2 | TB-44 | `pytest -q tests/broker -k host` | `artifacts/epic_9/E9.2_cycle_receipt.md` |
| E9.3 | TB-45 | broker `/status` shows the host join, the lease, the drain, and the drop after the network cut | `artifacts/epic_9/E9.3_cycle_receipt.md` |
| E10.1 | TB-46 | Prometheus/broker query for local-fallback share over 14 days; alert rule present (`promtool check rules`) | `artifacts/epic_10/E10.1_cycle_receipt.md` |
| E10.2 | TB-47 | Proxmox config and node exporter both show 12 vCPU / 64 GiB; 14-day `max_over_time` memory query | `artifacts/epic_10/E10.2_cycle_receipt.md` |
| E10.3 | TB-48 | same queries; `hardware.md` updated and validated | `artifacts/epic_10/E10.3_cycle_receipt.md` |
| E11.1 | TB-49 | `python3 scripts/validate_docs.py` in trantor.lab passes | `artifacts/epic_11/E11.1_cycle_receipt.md` |
| E11.2 | TB-50 | each keep criterion's query and denominator in the review | `artifacts/epic_11/E11.2_cycle_receipt.md` |
| E12.1 | TB-51 | closure scan: every work card under TB-15 is Done (YouTrack query `subtask of: TB-15 State: -Done` returns nothing) | `artifacts/epic_12/E12.1_cycle_receipt.md` |
