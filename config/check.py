"""Validate config/pools.yml and config/machines.yml. Usage: python3 -m config.check [dir]"""
import sys
from pathlib import Path

import yaml

TIERS = {"fast", "elastic"}
MAX_GIB = 64


def check_pools(doc: dict) -> list[str]:
    errs = []
    for name, p in (doc.get("pools") or {}).items():
        if not p.get("image"):
            errs.append(f"pool {name}: missing image")
        for t in p.get("tiers") or []:
            if t not in TIERS:
                errs.append(f"pool {name}: unknown tier {t!r}")
        if not isinstance(p.get("guest_user", "ubuntu"), str) or not p.get("guest_user", "ubuntu"):
            errs.append(f"pool {name}: guest_user must be a non-empty login name")
        if not p.get("tiers"):
            errs.append(f"pool {name}: no tiers")
    for k, s in (doc.get("kinds") or {}).items():
        if not isinstance(s, int) or isinstance(s, bool) or s <= 0:
            errs.append(f"kinds: {k} must be a positive number of seconds")
    b = doc.get("elastic_budget") or {}
    if b.get("max_gib", 0) > MAX_GIB:
        errs.append(f"elastic_budget: max_gib {b['max_gib']} over {MAX_GIB}")
    return errs


def check_machines(doc: dict) -> list[str]:
    names = [m.get("name") for m in doc.get("fast") or []]
    return [f"machines: duplicate name {n}" for n in sorted(set(names)) if names.count(n) > 1]


def check_dir(d: Path) -> list[str]:
    return check_pools(yaml.safe_load((d / "pools.yml").read_text())) + check_machines(
        yaml.safe_load((d / "machines.yml").read_text())
    )


if __name__ == "__main__":
    errs = check_dir(Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent)
    print("\n".join(errs) or "config ok")
    sys.exit(1 if errs else 0)
