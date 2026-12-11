"""config/images.yml: the approved image list and the last good build of each."""
import hashlib
import os
from pathlib import Path

import yaml

IMAGES_YML = Path(__file__).resolve().parents[1] / "config" / "images.yml"
PROVIDERS = {"terminus", "proxmox"}


def load(path: Path = IMAGES_YML) -> dict:
    return (yaml.safe_load(path.read_text()) or {}).get("images") or {}


def save(images: dict, path: Path = IMAGES_YML) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(yaml.safe_dump({"images": images}, sort_keys=False, width=200))
    os.replace(tmp, path)


def validate(images: dict) -> list[str]:
    errs = []
    for name, e in images.items():
        if not e.get("repo") or not e.get("branch"):
            errs.append(f"image {name}: repo and branch are required")
        if not e.get("providers") or set(e["providers"]) - PROVIDERS:
            errs.append(f"image {name}: providers must be a non-empty subset of {sorted(PROVIDERS)}")
        if bool(e.get("file")) != bool(e.get("sha256")):
            errs.append(f"image {name}: file and sha256 are set together")
        if e.get("file") and e["file"].split("-")[0] != name:
            errs.append(f"image {name}: file {e['file']} is not named <image>-<date>-<sha>.qcow2")
    return errs


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def image_file(project: str, date: str, commits: dict[str, str]) -> str:
    """<project>-<date>-<sha>.qcow2; sha is the commit, or a digest of all of them when several repos feed one image."""
    if len(commits) == 1:
        short = next(iter(commits.values()))[:7]
    else:
        short = hashlib.sha256("\n".join(f"{r}@{c}" for r, c in sorted(commits.items())).encode()).hexdigest()[:7]
    return f"{project}-{date}-{short}.qcow2"


def record(images: dict, project: str, file: str, sha256: str, commits: dict[str, str], date: str) -> dict:
    """Return images with `project` pointing at the new build; the old good build moves to `previous`."""
    cur = images[project]
    new = dict(cur)
    if cur.get("file"):
        new["previous"] = {"file": cur["file"], "sha256": cur["sha256"]}
    new.update(file=file, sha256=sha256, commits=commits, built=date)
    return {**images, project: new}
