"""The image build pipeline (design 4.11). Everything that touches a VM, a repo or the bucket is passed in, so the
pipeline is tested without any of them; builder/live.py holds the real ones."""
import shutil
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from builder import contract, images, scan

BUILDER_DIR = Path(__file__).resolve().parent
REMOTE_SRC = "/opt/src"


class BuildFailed(RuntimeError):
    """The build, the secret scan or the smoke run failed; nothing was published and images.yml is unchanged."""


class SecretsFound(BuildFailed):
    def __init__(self, findings):
        super().__init__(f"secret scan refused the image: {len(findings)} finding(s): " + "; ".join(findings[:20]))
        self.findings = findings


class Backend(Protocol):
    def boot(self) -> object: ...                       # throwaway fenced VM from the Ubuntu 24.04 cloud image
    def put(self, vm, local: Path, remote: str) -> None: ...
    def run(self, vm, argv: list[str], env: dict[str, str]) -> int: ...
    def export(self, vm, dest: Path) -> None: ...       # power off, flatten to a compressed qcow2 at dest
    def destroy(self, vm) -> None: ...
    def mounted(self, image: Path) -> AbstractContextManager[Path]: ...   # read-only view of the image's root filesystem
    def smoke(self, image: Path, marker: str) -> bool: ...        # boot a fenced copy, run marker as `tester`


@dataclass
class Source:
    name: str      # repo basename, the directory under /opt/src
    repo: str
    commit: str
    tree: Path     # checkout of exactly that commit, no .git


def build(project: str, *, backend: Backend, fetch: Callable[[str, str, str | None], tuple[str, Path]],
          publish: Callable[[Path, str], None], images_path: Path, marker: str, workdir: Path, date: str,
          authorized_keys: str, commit: str | None = None, log: Callable[[str], None] = print) -> str:
    """Build, scan, smoke-run, upload and record one image. Returns the file name, or "" when that build already exists."""
    imgs = images.load(images_path)
    if project not in imgs:
        raise BuildFailed(f"{project} is not in images.yml; the owner approves new images")
    entry = imgs[project]
    repos = [(entry["repo"], entry["branch"])] + [(r["repo"], r["branch"]) for r in entry.get("extra_repos") or []]
    sources = []
    for i, (repo, branch) in enumerate(repos):
        sha, tree = fetch(repo, branch, commit if i == 0 else None)
        sources.append(Source(repo.rsplit("/", 1)[-1], repo, sha, tree))
        errs = contract.check(tree / "test-image") or contract.run_check_sh(tree / "test-image")
        if errs:
            raise BuildFailed(f"{repo}@{sha[:7]} test-image/ contract: " + "; ".join(errs))
    commits = {s.repo: s.commit for s in sources}
    name = images.image_file(project, date, commits)
    if entry.get("file") == name:
        log(f"{name} is already the current image")
        return ""
    image = Path(workdir) / name
    vm = backend.boot()
    try:
        env = {"TB_AUTHORIZED_KEYS": authorized_keys}
        backend.put(vm, BUILDER_DIR / "base.sh", "/tmp/base.sh")
        backend.put(vm, BUILDER_DIR / "finish.sh", "/tmp/finish.sh")
        _run(backend, vm, ["sudo", "-E", "bash", "/tmp/base.sh"], env, "base")
        for s in sources:
            backend.put(vm, s.tree, f"{REMOTE_SRC}/{s.name}")
        for s in sources:
            d = f"{REMOTE_SRC}/{s.name}"   # handed to tester after the tools: the warm-up writes there (npm ci)
            _run(backend, vm, ["sudo", "-E", "bash", "-c", f"cd {d} && bash test-image/tools.sh && chown -R tester: {d}"], env, f"tools {s.name}")
        for s in sources:
            _run(backend, vm, ["sudo", "-u", "tester", "-H", "-E", "bash", "-c", f"cd {REMOTE_SRC}/{s.name} && bash test-image/warmup.sh"], env, f"warmup {s.name}")
        _run(backend, vm, ["sudo", "bash", "/tmp/finish.sh"], env, "finish")
        backend.export(vm, image)
    finally:
        backend.destroy(vm)
        for s in sources:
            shutil.rmtree(s.tree, ignore_errors=True)
    try:
        with backend.mounted(image) as root:
            findings = scan.scan_tree(root, entry.get("scan_allow") or [])
        if findings:
            raise SecretsFound(findings)
        if not backend.smoke(image, marker):
            raise BuildFailed(f"smoke run failed: {marker!r}; the last good image stays in use")
        sha = images.sha256_file(image)
        publish(image, name)
    except BaseException:
        image.unlink(missing_ok=True)   # a refused image never stays on disk
        raise
    # re-read: another build of a different project may have updated images.yml meanwhile
    images.save(images.record(images.load(images_path), project, name, sha, commits, date), images_path)
    log(f"published {name} sha256={sha}")
    return name


def _run(backend, vm, argv, env, step):
    rc = backend.run(vm, argv, env)
    if rc != 0:
        raise BuildFailed(f"step {step} exited {rc}")
