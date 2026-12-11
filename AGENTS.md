# Agent instructions

1. Read `docs/design.md` before changing anything. It is the design of record; change it first when the plan changes, then the YouTrack article TB-A-1.
2. Work is tracked in YouTrack project `TB`. Do not start a card whose prerequisites ("depends on") are open, and do not act on a decision still open in TB-1.
3. `terminus` is the owner's machine and is treated as production. The broker reaches it only through `lab-test-agent`; never add logins, sudo or libvirt rights for anything else.
4. Never write tokens, webhook addresses, secret values or Semaphore task objects into this repository, logs or tickets. Name the Vault path instead.
5. Guest size changes and new test images need the owner's approval.
6. Lab-wide docs (hardware, network, runbooks) live in `trantor.lab`; link to them, do not copy them.
