"""The `test-image/` folder contract a project repo provides (see builder/README.md). Usable in a project's own CI:
python3 -m builder.contract test-image"""
import re
import subprocess
import sys
from pathlib import Path

REQUIRED = ["tools.sh", "warmup.sh", "versions.env", "check.sh"]
KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]*_VERSION=([^\s#]+)$")
UNPINNED = {"latest", "stable", "lts", "nightly", "master", "main", "*"}


def check(folder: Path) -> list[str]:
    folder, errs = Path(folder), []
    for name in REQUIRED:
        if not (folder / name).is_file():
            errs.append(f"missing {name}")
    if errs:
        return errs
    for name in ("tools.sh", "warmup.sh", "check.sh"):
        text = (folder / name).read_text()
        if not text.startswith("#!/usr/bin/env bash"):
            errs.append(f"{name}: first line must be #!/usr/bin/env bash")
        if "set -Eeuo pipefail" not in text and "set -euo pipefail" not in text:
            errs.append(f"{name}: must set -euo pipefail")
    n = 0
    for i, line in enumerate((folder / "versions.env").read_text().splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        m = KEY_RE.match(line)
        if not m:
            errs.append(f"versions.env:{i}: want NAME_VERSION=<exact version>, got {line!r}")
        elif m.group(1).lower() in UNPINNED or not re.search(r"\d", m.group(1)):
            errs.append(f"versions.env:{i}: {line.split('=')[0]} is not an exact version")
        else:
            n += 1
    if not n and not errs:
        errs.append("versions.env: no pinned versions")
    if "versions.env" not in (folder / "tools.sh").read_text():
        errs.append("tools.sh: must read versions.env")
    return errs


def run_check_sh(folder: Path) -> list[str]:
    """check.sh runs in the repo checkout and exits nonzero when the project's CI pins differ from versions.env."""
    folder = Path(folder)
    r = subprocess.run(["bash", "check.sh"], cwd=folder, capture_output=True, text=True, check=False)
    return [] if r.returncode == 0 else [f"check.sh exit {r.returncode}: {(r.stdout + r.stderr).strip()[-400:]}"]


if __name__ == "__main__":
    errs = check(Path(sys.argv[1] if len(sys.argv) > 1 else "test-image"))
    print("\n".join(errs) or "contract ok")
    sys.exit(1 if errs else 0)
