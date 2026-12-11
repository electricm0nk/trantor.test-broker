# Agent instructions

1. Read `docs/design.md` before changing anything. It is the design of record; change it first when the plan changes, then the YouTrack article TB-A-1.
2. Work is tracked in YouTrack project `TB`. Do not start a card whose prerequisites ("depends on") are open, and do not act on a decision still open in TB-1.
3. `terminus` is the owner's machine and is treated as production. The broker reaches it only through `lab-test-agent`; never add logins, sudo or libvirt rights for anything else.
4. Never write tokens, webhook addresses, secret values or Semaphore task objects into this repository, logs or tickets. Name the Vault path instead.
5. Guest size changes and new test images need the owner's approval.
6. Lab-wide docs (hardware, network, runbooks) live in `trantor.lab`; link to them, do not copy them.
7. Blockers and deferrals follow `docs/conduct/blocker-doctrine.md` and `docs/conduct/deferral-doctrine.md`.

## Retrospective Logging

When you catch an error, hit an incident, defer work, or redo something, emit a one-line event to
the retrospective log via `python3 tools/retro.py`. The
log is append-only and survives the run even when the working tree does not — a git diff shows what
changed, not what went wrong along the way or what someone believed before it was corrected.

- **Correction:** `retro correction --subject <who-was-wrong> --claimed <claimed-value> --actual <real-value> --verified-by <command-or-check>`.
  The `--verified-by` field is **required**. An unverified correction is not a finding — it is just
  a second, competing assertion, and the log should not carry those.
- **Incident, deferral, rework:** use the matching event type (`incident`, `deferral`, `rework`).
  Run the tool's own help for that type to see its required fields; don't guess at a shape.
- **Reference:** `tools/retro-schema.json` (events land in `docs/retro/events/`).

**Emit at the moment it happens.** Never batch events for the end of a session, and never
reconstruct them afterward from a summary or a chat transcript. A correction written from memory
after the fact has already lost the exact claimed value, the exact actual value, or the check that
proved it — the three things that make it useful to whoever reads the log later.

**Set an actor identity per agent or role** (an environment variable such as `RETRO_ACTOR`, or
whatever your tool uses) before it runs, so every event in a multi-agent or multi-role run is
attributable to the specific agent or role that produced it, not to a shared, anonymous default.

**Why this exists:** a log kept honest in the moment is the only record that survives disagreement
about what happened. If corrections, incidents, and deferrals are only ever described in prose after
the fact, the story tends to drift toward whoever tells it last. A structured, append-only,
verified-at-write-time log is what settles that argument — and it only works if every agent writes
to it as events happen, not as a closing summary.
