"""python3 -m builder build <project> [--commit SHA] | check [dir]   (build needs the env named in builder/live.py)"""
import argparse
import os
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

import yaml

from builder import build, contract, images
from builder.live import LiveBackend, fetch_repo, publish_s3


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="builder")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("project")
    b.add_argument("--commit", help="pin the primary repo to this commit instead of the branch head")
    b.add_argument("--images", type=Path, default=images.IMAGES_YML)
    b.add_argument("--workdir", type=Path)
    c = sub.add_parser("check", help="validate a project's test-image/ folder (for the project's CI)")
    c.add_argument("dir", type=Path, nargs="?", default=Path("test-image"))
    a = ap.parse_args(argv)
    if a.cmd == "check":
        errs = contract.check(a.dir) or contract.run_check_sh(a.dir)
        print("\n".join(errs) or "contract ok")
        return 1 if errs else 0
    pools = yaml.safe_load((Path(__file__).resolve().parents[1] / "config" / "pools.yml").read_text())["pools"]
    marker = pools[a.project]["marker"]
    keys = Path(os.environ["BUILD_AUTHORIZED_KEYS"]).read_text().strip()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            build.build(a.project, backend=LiveBackend(), fetch=fetch_repo, publish=publish_s3, images_path=a.images,
                        marker=marker, workdir=a.workdir or Path(tmp), date=datetime.now(UTC).strftime("%Y%m%d"),
                        authorized_keys=keys, commit=a.commit)
    except build.BuildFailed as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
