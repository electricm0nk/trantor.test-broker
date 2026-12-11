---
title: STC-01 — Workflow instruction
bundle_id: STC-01
artifact_type: workflow-instruction
canonical_branch: stc-01-test-broker
date: 2026-12-11
---

# STC-01 — Workflow instruction (scripted dispatch)

> ## ⚠️ OPERATING METHOD — REQUIRED FOR THIS BUNDLE ⚠️
>
> Dispatched from a live Claude Code session with the `Workflow` tool (or single `Agent` calls for one cycle), never
> by a timer loop. The orchestrating session plans, dispatches, reads receipts and edits only this bundle's planning
> docs. Every cycle runs inside a dispatched agent.
>
> > ### 🟡 UNATTENDED MODE (owner directive 2026-12-11, `decisions.md` D-6)
> >
> > The owner is away. Cycles **do not ask questions**. They pick the safer default and record it in `progress.md`
> > and on their card (default-and-flag). A hard block (auth failure, refused permission, missing secret, owner
> > merge pending) is **recorded, not raised**: command and exit code in `progress.md`, the card tagged
> > `needs-todd` with the prepared change, and the orchestrator dispatches the next ready card. `decision-blocked` is
> > allowed; closure is a goal, not a stop signal. Provisional decisions D-1 to D-5 hold until the owner overturns
> > one on TB-1.

## 0. Bundle at a glance

- **Branch:** `stc-01-test-broker` in `electricm0nk/trantor.test-broker`; trunk `main`. Merges into this repo are
  pre-approved (D-7).
- **Board:** YouTrack project `TB`, board `test-broker STC-01`, Epic TB-15, work cards TB-16 to TB-51 (one per
  criterion; map in `epic-breakdown.md`). Intake tag `test-broker-intake`.
- **Cadence:** none; dispatch is a live session.
- **Epics / criteria:** 12 / 36.
- **First build value:** see §8.

## 1. Pre-launch checklist (run 2026-12-11; output pasted)

1. **Board reachable** (from Hermes, AppRole):
   ```
   login ok
   board: 200 ['test-broker STC-01']
   epic: 200 TB-15 STC-01 Test machine broker ['Epic', 'Open']
   work cards under TB-15: 200 36
   ```
2. **Bundle branch on the remote, ahead of trunk:**
   ```
   $ git ls-remote origin refs/heads/stc-01-test-broker refs/heads/main
   45c2a4811f21dc05e353579d4df24949adc73053  refs/heads/main
   10f04199a4bf8b195f9d6527e01fe880aab13ba7  refs/heads/stc-01-test-broker
   $ git rev-list --count origin/main..origin/stc-01-test-broker
   4
   ```
3. **Predecessor merged:** none (first bundle of this repo).
4. **Credentials present** (Hermes AppRole, `vault kv metadata get`, nothing printed):
   ```
   vault hermes/youtrack/cloud: present
   vault hermes/test-broker/agent: MISSING
   vault hermes/test-broker/clients: MISSING
   vault hermes/test-broker/proxmox: MISSING
   ```
   The three `test-broker` paths come from the owner's scripts (`ops/owner/`), which the owner was running at authoring
   time. No cycle needs them before E2.3, E4.4 and E6.1; those cycles re-check and record a block if still missing.
5. **Working tree clean:** `git status --porcelain | wc -l` → `0`.
6. **Doctrine gates:** `ls docs/conduct/` → `blocker-doctrine.md  deferral-doctrine.md`; `python3 tools/retro.py --help`
   prints its usage. The audits in §6 are the enforcement.
7. **Build counter:** `gh run list -L 1 --json number -q length` → `0` (no Actions runs yet). See §8.
8. **Artifact directories:** `artifacts/epic_1` … `artifacts/epic_12` exist; files other than `.gitkeep`: `0`.

## 2. Orchestration mode

- **Dispatch:** `Workflow` tool scripts from the live session, one phase per `epic-breakdown.md` map row group; or one
  `Agent` call per cycle when only one is ready. The map in `epic-breakdown.md` is the concurrency source of truth.
- **Models (always set explicitly):** `sonnet` for every build, test-first and live-proof cycle; `opus` for E11.2 and
  E12.1 and any adversarial verification; `haiku` for housekeeping (release notes, progress tidying).
- **Ready rule:** a cycle is dispatched only when every cycle in its `Parallel?` column is `complete`, its date gate
  has passed, and its owner step (if any) has either been done or is the part it waits on at the end.

### 2.1 Agent environment

Every dispatch prompt sets and states:
- `RETRO_ACTOR=stc01-<cycle>` (e.g. `stc01-E4.1`); retro events via `python3 tools/retro.py`.
- Working copy: a worktree of this repo on a cycle branch `stc01/<cycle>` from `origin/stc-01-test-broker`, or for
  another repo a fresh clone on branch `tb-stc01-<cycle>`.
- **Vault and YouTrack only on Hermes with the AppRole** (`tools/yt-card.sh`; for Vault reads, a script run on Hermes
  that logs in from `~/.hermes/vault-approle.env`). Never use a `VAULT_TOKEN` found in the local shell: on the owner's
  desktop it is a root token (D-9). Never print a token, a webhook address or a Semaphore task object.
- **Test lanes:** this repo's suites run locally in the worktree (`pytest -q <scoped paths>`); live proofs run from
  Hermes (`ssh ubuntu@hermes`), which the `terminus` guests already accept. No codex test lanes are used.

### 2.2 Execution boundary

The orchestrating session never edits `broker/`, `agent/`, `lease/`, `builder/`, `config/`, `tests/` or another
repo's files. It edits only this bundle's planning docs and `progress.md`. A scope surprise is a re-dispatch with the
corrected scope, never an inline fix.

### 2.3 Retro events

Emit at the moment it happens: `correction` (with `--verified-by`), `incident`, `near-miss`, `deferral`, `rework`,
`verification`, `note`. Every YouTrack step that fails or needs a workaround is a `note --tag youtrack`.

### 2.4 Dispatch script shape

```javascript
export const meta = {
  name: 'stc-01-wave',
  description: 'STC-01 test broker: dispatch the ready cycles',
  phases: [{ title: 'Ready cycles' }],
}
const RESULT = { type: 'object', required: ['cycle', 'status', 'commit', 'card', 'receipt'],
  properties: { cycle: {type: 'string'}, status: { enum: ['complete', 'partial', 'blocked-escalated'] },
    commit: {type: 'string'}, card: {type: 'string'}, receipt: {type: 'string'}, notes: {type: 'string'} } }
phase('Ready cycles')
const results = await parallel(READY.map(c => () =>
  agent(cyclePrompt(c), { model: c.tier, phase: 'Ready cycles', isolation: 'worktree', schema: RESULT, label: `E${c.id}` })))
// gate on results[i].status, never on prose; then check `git log origin/stc-01-test-broker` for each commit
```

`cyclePrompt(c)` embeds: the criterion text and files from `epic-breakdown.md`, §2.1, §6 verbatim, §2.5, the receipt
schema §7, and the unattended-mode callout. Cycles that touch the same `agent/` or `broker/` files are never in the
same `parallel()` (see the partition rules in `epic-breakdown.md`).

### 2.5 One turn only

A dispatched agent is never resumed. Wait for slow work inside the turn; scope test runs to the touched paths;
commit and push before ending the turn even for a partial result. The orchestrator checks the commit log and files,
not the agent's summary.

## 3. Per-epic map

`epic-breakdown.md` "Parallel/serial map" (one row per cycle with its card) and its file-touch partitions are the
binding map; they are not repeated here.

## 4. File-touch verification

Verified 2026-12-11:
- This repo: `docs/design.md`, `ops/owner/`, `tools/`, `docs/conduct/` exist; `broker/`, `agent/`, `lease/`,
  `builder/`, `config/`, `tests/` do not yet exist and are created by E1.1.
- `terminus.infra` (origin/main): `platforms/terminus/ansible/playbooks/provision-guests.yml`,
  `platforms/terminus/ansible/{inventory,vars}`, `platforms/k3s/argocd/apps/`, `platforms/k3s/manifests/` exist.
- `codex` (origin/develop at design time `695e4a98b4`): `scripts/run_tests.sh`, `scripts/compile-cache.sh` exist;
  `test-image/` does not and is created by E7.2. Each codex cycle re-verifies at the then-current `origin/develop`.
- `trantor.lab`: `docs/runbooks/terminus-kvm-host.md`, `docs/runbooks/agent-vault-access.md`,
  `docs/architecture/hardware.md`, `docs/reference/source-of-truth-map.md` exist; `docs/runbooks/test-broker.md` does
  not and is created by E11.1.

## 5. Concurrent-write protocol

```bash
git fetch origin stc-01-test-broker && git rebase origin/stc-01-test-broker && git push origin HEAD:stc-01-test-broker
```
Retry up to 5 times on a non-fast-forward; never force-push; after 5 failures report `CLAIM-EXISTS`. Re-fetch and
re-read `progress.md` immediately before editing it. Other repos: push the cycle branch and open a PR; never push to
their trunk.

## 6. Per-cycle procedure (inside the dispatched agent)

0. `tools/yt-card.sh state <card> "In Progress"`.
1. Base check — stop on failure:
   ```bash
   git fetch origin stc-01-test-broker && git rebase origin/stc-01-test-broker
   test -f docs/design.md && test -d docs/stc/stc-01-test-broker || { echo 'WRONG BASE'; exit 1; }
   ```
2. Audits on the diff (define the base first):
   ```bash
   BASE=$(git merge-base HEAD origin/main)
   SCOPE='broker agent lease builder config ops'
   # identifier audit: no bundle or card ids in shipping code
   git diff -U0 "$BASE"...HEAD -- $SCOPE | grep -nE '^\+.*(\bstc-?0?1[-_]|\bTB-[0-9]+)' || echo OK_NO_BUNDLE_TAGS
   # no-stub audit
   git diff -U0 "$BASE"...HEAD -- $SCOPE | grep -niE '^\+.*\b(STUB|MOCK|placeholder|not yet implemented|todo|fixme|hack)\b' || echo OK_NO_TOKENS
   # secrets audit (whole diff, docs included)
   git diff -U0 "$BASE"...HEAD | grep -nE '^\+.*(hvs\.|ghp_|github_pat_|PRIVATE KEY|Bearer [A-Za-z0-9._-]{20,}|/api/project/[0-9]+/integrations|semaphore[^ ]*hook|X-Semaphore-Task-Id:)' || echo OK_NO_SECRETS
   ```
   For a cycle in another repo, run the same three greps there with that repo's shipping paths.
3. Test-first: RED (show it fails for the intended reason) → GREEN → run the scoped suite.
4. Re-run the three audits; all must print `OK_*`. A single hit is fixed inline and re-audited.
5. Receipt `docs/stc/stc-01-test-broker/artifacts/epic_<n>/E<cycle>_cycle_receipt.md` (§7).
6. Commit and push (§5); merge the cycle branch into `stc-01-test-broker` (pre-approved, D-7).
7. Update `progress.md` (re-fetch first).
8. YouTrack: `complete` → `tools/yt-card.sh state <card> Done "<sha> <receipt path>"`; `partial` → comment the
   remainder, leave `In Progress`; owner wait or `blocked-escalated` → `tools/yt-card.sh tag <card> needs-todd
   "<question, up to 3 options and the pick, or the owner step with the exact command/PR>"`.
9. Return the typed result (§2.4) and a short report: criterion, files, SHAs, audits, red→green, receipt, card,
   discoveries, next step.

## 7. Receipt schema

```markdown
# Cycle E<id> — <epic name> / <criterion title>

- **Card ID:** TB-<n>
- **Commit SHA:** <sha>
- **Files touched:** <list>
- **Identifier audit:** OK_NO_BUNDLE_TAGS | <hits>
- **No-stub audit:** OK_NO_TOKENS | <hits>
- **Secrets audit:** OK_NO_SECRETS | <hits>
- **Acceptance criterion:** <verbatim from epic-breakdown.md>
- **Figures + re-derive commands:** <each number with its command and denominator>
- **Row-count command output:** <literal output of the count on this cycle's artifact, e.g. pytest summary line>
- **Build scope verified:** <what ran, result, SHA>
- **Movement, four buckets:** closure / reclassification / reachability / measurement-correction
- **Status:** complete | partial | blocked-escalated
- **Remainder (partial only):** <by sub-cause, summing to the total>
- **Notes:** <judgment calls, default-and-flag picks>
- **Next-cycle plan:** <what follows>
```

## 8. Self-heal posture and build value

- Self-healable and non-self-healable cases: `risks-and-open-questions.md`. A `## Open blockers` entry in
  `progress.md` is a request for an owner ruling, never a closure path.
- **Build value (D-5):** images are `0.1.<run number>` of the release workflow. No Actions run exists at authoring
  time (`gh run list` → 0), so the first concrete value is fixed by E4.4's first release run and recorded in its
  receipt; it is expected to be `0.1.1`.
- Disk: after each parallel wave, check free disk and the worktree list; prune merged, unlocked worktrees.

## 9. Placeholder check

`grep -rn '<[a-z_-]*>' docs/stc/stc-01-test-broker/*.md` was run at authoring. Remaining hits are schema templates
(receipt fields, command arguments such as `<card>`, `<cycle>`, `<sha>`) and the `images.yml` fields the builder
fills in E7.1/E7.3; none is a value that should have been known at authoring.

## 10. Epic wrap-up (after every epic)

1. `python3 tools/retro.py summary --since <epic start>`; add the counts to the epic's last receipt.
2. Remove this epic's merged, unlocked worktrees and cycle branches.
3. No merge to `main` here.

## 11. Closure (E12.1)

1. Final scan: every work card under TB-15 is `Done` and every criterion `complete`; otherwise stop and report.
2. Retrospective `docs/retro/stc-01-test-broker-retrospective.md` from `retro.py summary --since 2026-12-11`, with a
   required section on how the YouTrack process worked; cite it from `references/README.md` in the same cycle.
3. Sweep all bundle worktrees and branches; report found vs removed.
4. Merge `stc-01-test-broker` into `main` (pre-approved, D-7); open no PR elsewhere.
5. Generate `release-notes.md`; close Epic TB-15.

## 12. Standing lessons

From the chassis template, binding here: a blocker is cleared or escalated, never deferred; a deferral names a
checked revisit condition; an estimate is marked as one; a recurring incident gets a check with an exit code; partitions
are summed by a command; measurement work that banks nothing is still a deliverable.
