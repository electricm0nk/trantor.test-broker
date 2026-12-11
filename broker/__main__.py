"""Run the broker: python -m broker. Env: BROKER_CONFIG (dir), BROKER_TOKEN_DIR (one file per project), BROKER_DB, BROKER_PORT."""
import logging
import os
import time
from pathlib import Path

import yaml

from broker.api import make_server
from broker.auth import Auth
from broker.leases import Leases
from broker.store import Store


def build(config_dir, token_dir, db, addr=("0.0.0.0", 8080)):
    cfg = Path(config_dir)
    pools = yaml.safe_load((cfg / "pools.yml").read_text())["pools"]
    fast = yaml.safe_load((cfg / "machines.yml").read_text()).get("fast") or []
    tokens = {p.name: p.read_text().strip() for p in Path(token_dir).iterdir() if p.is_file() and not p.name.startswith(".")}
    if not tokens:
        raise SystemExit(f"no project tokens in {token_dir}")
    leases = Leases(Store(db), time.time)
    for m in fast:
        if leases.s.one("SELECT 1 FROM machines WHERE name=?", m["name"]) is None:
            leases.add_machine(m["name"])
    return make_server(leases, Auth(tokens, pools), {m["name"]: m for m in fast}, addr)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    env = os.environ
    build(env.get("BROKER_CONFIG", "/app/config"), env.get("BROKER_TOKEN_DIR", "/run/broker-tokens"),
          env.get("BROKER_DB", "/data/broker.db"), ("0.0.0.0", int(env.get("BROKER_PORT", "8080")))).serve_forever()
