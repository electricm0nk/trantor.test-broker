# Test image library builder

Builds one qcow2 per project from the project's own `test-image/` folder, per `docs/design.md` 4.11. The list of approved
images and the last good build of each is `config/images.yml`. The same file boots on `terminus` and Proxmox.

    python3 -m builder check [test-image]      # contract check; a project's CI can run it
    python3 -m builder build <project> [--commit SHA]   # live build (Hermes; env in builder/live.py); Semaphore job: ops/semaphore/

## Pipeline

1. Resolve the primary repo's branch (or `--commit`) to one commit; fetch it as a plain tree (no `.git`, no token in it).
   Same for each `extra_repos` entry of the image. Contract check (below) and `check.sh` run on each tree before any VM exists.
2. Boot a throwaway VM linked-cloned from the Ubuntu 24.04 cloud-image template into Proxmox pool `test` behind `test-fence`
   (same fence settings and read-back as `broker/providers/proxmox.py`).
3. `builder/base.sh` (user `tester`, SSH, Docker, git, build tools, guest agent), then each repo's tree is copied to
   `/opt/src/<repo name>`; then every repo's `tools.sh` as root, then every repo's `warmup.sh` as `tester`.
4. `builder/finish.sh` deletes `/opt/src`, tmp, SSH host keys, build keys, shell history, credential files; cloud-init reset.
5. Power off, flatten with `qemu-img convert -c` to `<project>-<YYYYMMDD>-<sha7>.qcow2` (`<sha7>` is the commit, or a digest of
   all commits when several repos feed the image).
6. Secret scan of the image's root filesystem (read-only mount). Any finding refuses the build: the file is deleted, nothing is
   uploaded, `images.yml` is unchanged. Findings name paths, never contents.
7. Smoke run: a fenced VM boots the flattened image, and `marker` from `config/pools.yml` runs as `tester` in a login shell.
   Failure refuses the build.
8. Upload to bucket `vm-images`; then write `file`, `sha256`, `commits`, `built` into `config/images.yml`, moving the old
   `file`/`sha256` to `previous`. The old file is never deleted from the bucket by the builder. A refused build leaves the last
   good image and its `images.yml` entry untouched.

The secret scan skips file contents under `/usr/share`, `/usr/lib/python3*`, `/proc`, `/sys`, `/dev`, `/run`, `/var/lib/dpkg`,
`/etc/ssl/certs`, and dependency caches (`.cargo/registry`, `node_modules`, `.rustup`, `.pub-cache`, `go/pkg/mod`), where
vendored test fixtures hold sample keys. File names (`.env`, `.env.*`, SSH private keys, `.netrc`, `.git-credentials`,
`.vault-token`, `*.p12`, `*.pfx`) are checked everywhere. An image entry may carry `scan_allow: [globs relative to /]` for a
reviewed false positive; only this repository's owner approves that.

## The `test-image/` contract (what a project repo provides)

Folder `test-image/` at the repo root, on the branch named in `config/images.yml`:

| File | Must |
|---|---|
| `versions.env` | One `NAME_VERSION=<exact version>` per line (comments with `#` allowed). No `latest`, `stable`, `lts`, `nightly`, `main`, `*`, and every value contains a digit. These are the only version pins; `tools.sh` reads them. At least one line. |
| `tools.sh` | Runs as **root** in Ubuntu 24.04 on top of the base, cwd = the repo checkout root (`/opt/src/<repo name>`). Installs the project's tools at the versions in `versions.env` (`. test-image/versions.env`), system-wide (`/usr/local`, `/opt`, apt). Idempotent. Does not start services, does not write the repo's secrets, tokens, or `.env` files, needs no token and no private network access (the fence allows public internet only). |
| `warmup.sh` | Runs as user **`tester`** (login env, `$HOME=/home/tester`), cwd = the repo checkout root. Warms dependencies: fetch and build caches, `npm ci`, pre-pull service images (Docker is running). Persistent output goes under `$HOME` (cargo, npm, sccache, pub cache, Docker images) or `/opt/warm/<repo name>/`; everything under `/opt/src` is deleted after this step, so a cache that points into `/opt/src` must be relocated (for example `CARGO_TARGET_DIR=/opt/warm/<repo>/target`). |
| `check.sh` | Runs on the builder (not in the VM), cwd = `test-image/`. Exit 0 only if every version in `versions.env` appears literally in the project's CI file(s), and CI pins nothing that `versions.env` lacks. Prints the mismatch and exits non-zero otherwise. The project's CI should run it too. |

Every `.sh` starts with `#!/usr/bin/env bash` and sets `-euo pipefail` (`set -Eeuo pipefail` also accepted); `tools.sh` must
reference `versions.env`. `python3 -m builder check test-image` enforces these (and runs `check.sh`).

Rules for all scripts: no secrets, tokens, keys or `.env` files, ever (the scan refuses the image, and the bucket is public-read
on the LAN). Exit non-zero on any failure; there is no retry. After warm-up the image must satisfy the pool's `marker` in
`config/pools.yml` (for example `rustc --version`) for user `tester` in `bash -lc`, so put tool paths in `/etc/profile.d/`
from `tools.sh`. Pinned base facts a script may rely on: Ubuntu 24.04, user `tester` with passwordless sudo and the `docker`
group, `docker.io` and compose v2, `git`, `curl`, `jq`, `build-essential`, `pkg-config`, `libssl-dev`, `python3`, `xvfb`.

Per project (E7.2, E8.2, E8.3 author these):
- `codex`: `RUST_VERSION=1.96.0`, `NODE_VERSION=22.x.y`, `SCCACHE_VERSION`, `MOLD_VERSION`; Tauri system libraries via apt; warm-up
  `cargo fetch` and a dependency build of `develop`, `npm ci`, the PCGen oracle. Marker `rustc --version`.
- `tripbinder`: Rust stable pinned to an exact version, `FLUTTER_VERSION=3.47.5`, Helm, Docker; warm-up `cargo fetch` and a
  dependency build, `flutter pub get` and `build_runner`, pre-pull Postgres 17 and MinIO images. Marker `flutter --version`.
- `fourdogs` (three repos, one image, `extra_repos` in `images.yml`): `GO_VERSION` (from `go.mod`), `SQLC_VERSION=1.30.0`,
  `NODE_VERSION`, `UV_VERSION`, Python 3.12+; each repo has its own `test-image/` with its own tools and warm-up
  (`go mod download`; `npm ci`; `uv sync`; pre-pull Postgres 16). The tools scripts of the three repos run in the order
  `fourdogs-central`, `fourdogs-central-ui`, `central-mcp-server` (the `images.yml` order); a tool two repos need is installed
  idempotently in both. Marker `go version`.

New images need the owner's approval: add the entry to `config/images.yml` (repo, branch, providers) in a PR the owner merges.

## Owner and ops prerequisites for the first live build (after the Proxmox fence proof)

- A Proxmox template `ubuntu-2404-cloud` (name in `BUILD_TEMPLATE`): the Ubuntu 24.04 cloud image imported to a VM, `--agent 1`,
  `--scsi0` disk resized to 60G, cloud-init drive, `--ciuser ubuntu`, `--sshkeys` holding the build key's public half, then
  `qm template`. Kept out of pool `test` so it is never a build or lease target.
- On Hermes: `libguestfs-tools`, `awscli`, the build key pair, and a file of public keys (`BUILD_AUTHORIZED_KEYS`) that must contain
  the build key's public half (the smoke run logs in as `tester`) and the broker's key.
- Access for the builder to the Proxmox host (`PVE_SSH`) to run `qm`, `pvesm path`, `qemu-img`: the Proxmox API token cannot export
  a disk. Which credential this is is the owner's decision; nothing in this repo grants it.
- Vault `hermes/test-broker/builder` (to be created by the owner): `GH_TOKEN`, `VM_IMAGES_ENDPOINT`, `AWS_ACCESS_KEY_ID`,
  `AWS_SECRET_ACCESS_KEY`. Never in an image, a repo or a log.
