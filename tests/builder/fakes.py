"""A fake build backend: records what the pipeline asks of it, no VM, no repo, no bucket."""
import contextlib
from pathlib import Path

import yaml

GOOD = {"tools.sh": "#!/usr/bin/env bash\nset -euo pipefail\n. ./test-image/versions.env\n",
        "warmup.sh": "#!/usr/bin/env bash\nset -euo pipefail\n",
        "check.sh": "#!/usr/bin/env bash\nset -euo pipefail\n",
        "versions.env": "RUST_VERSION=1.96.0\nNODE_VERSION=22.11.0\n"}


def make_tree(base: Path, files=GOOD) -> Path:
    d = base / "test-image"
    d.mkdir(parents=True)
    for n, t in files.items():
        (d / n).write_text(t)
    return base


class FakeBackend:
    def __init__(self, root: Path, smoke_ok=True, plant=None, fail_step=None):
        self.root, self.smoke_ok, self.plant, self.fail_step = root, smoke_ok, plant, fail_step
        self.calls, self.destroyed, self.smoked = [], [], []

    def boot(self):
        self.calls.append("boot")
        return "vm1"

    def put(self, vm, local, remote):
        self.calls.append(f"put {remote}")

    def run(self, vm, argv, env):
        self.calls.append("run " + " ".join(argv[-1:]))
        return 7 if self.fail_step and self.fail_step in " ".join(argv) else 0

    def export(self, vm, dest):
        self.calls.append("export")
        Path(dest).write_bytes(b"qcow2-bytes")

    def destroy(self, vm):
        self.destroyed.append(vm)

    @contextlib.contextmanager
    def mounted(self, image):
        self.root.mkdir(exist_ok=True)
        if self.plant:
            p = self.root / self.plant[0]
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(self.plant[1])
        yield self.root

    def smoke(self, image, marker):
        self.smoked.append(marker)
        return self.smoke_ok


def write_images(path: Path, **extra):
    path.write_text(yaml.safe_dump({"images": {"codex": {"repo": "o/codex", "branch": "develop",
                                                          "providers": ["terminus", "proxmox"], **extra}}}))
