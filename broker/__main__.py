"""Run the broker: python -m broker.

Env: BROKER_CONFIG (dir with pools.yml, machines.yml), BROKER_TOKEN_DIR (one file per project), BROKER_AGENT_DIR (files
`token` and `url`: Vault hermes/test-broker/agent), BROKER_SSH_DIR (files `private_key`, `known_hosts`: Vault hermes/test-broker/guest-ssh; default /run/broker-ssh,
absent means keyless probes), BROKER_PROXMOX_DIR (files `token_id`, `token_secret`, `api_url`,
optional `pool` and `ca_cert` (the cluster's root CA, PEM): Vault hermes/test-broker/proxmox; absent means no elastic tier), BROKER_DB, BROKER_PORT,
BROKER_TICK_S (health loop interval, default 60).
"""
import logging
import os
import signal
import threading
import time
from pathlib import Path

import yaml

from broker.api import make_server
from broker.auth import Auth
from broker.health import INTERVAL_S, Monitor, setup_ssh
from broker.leases import Leases
from broker.providers.proxmox import ProxmoxProvider, PveApi
from broker.providers.terminus import TerminusProvider
from broker.routing import Router
from broker.store import Store
from config.check import check_dir

log = logging.getLogger("broker")


def _read(d, name):
    f = Path(d) / name if d else None
    return f.read_text().strip() if f and f.is_file() else None


def build_providers(pools, fast_rows, agent_dir, proxmox_dir, budget=None):
    """{tier: Provider}. The agent is required; Proxmox is left out cleanly when its token files are absent."""
    token, url = _read(agent_dir, "token"), _read(agent_dir, "url")
    if not token or not url:
        raise SystemExit(f"no agent url and token in {agent_dir}")
    providers = {"fast": TerminusProvider(url, token, fast_rows, pools)}
    px = {k: _read(proxmox_dir, k) for k in ("token_id", "token_secret", "api_url", "pool")}
    if px["token_id"] and px["token_secret"] and px["api_url"]:
        ca = Path(proxmox_dir) / "ca_cert"
        api = PveApi(px["api_url"], px["token_id"], px["token_secret"], cafile=str(ca) if ca.is_file() else None)
        providers["elastic"] = ProxmoxProvider(api, pools, budget or {}, pool=px["pool"] or "test")
    else:
        log.warning("no proxmox credentials in %s: elastic tier disabled", proxmox_dir)
    return providers


class Broker:
    def __init__(self, server, leases, monitor, lock, tick_s):
        self.server, self.leases, self.monitor, self.lock, self.tick_s = server, leases, monitor, lock, tick_s
        self.stopped = threading.Event()

    def tick(self):
        with self.lock:
            self.monitor.tick()
            self.leases.daily_job()

    def _loop(self):
        while not self.stopped.wait(self.tick_s):
            try:
                self.tick()
            except Exception:   # one bad round (agent down, Proxmox error) must not end the loop
                log.exception("health loop round failed")

    def run(self):
        timer = threading.Thread(target=self._loop, name="health-loop", daemon=True)
        timer.start()
        try:
            self.server.serve_forever()
        finally:
            self.stopped.set()
            timer.join(10)
            self.server.server_close()

    def stop(self):
        threading.Thread(target=self.server.shutdown).start()   # shutdown() blocks while serve_forever runs on the caller


def build(config_dir, token_dir, db, addr=("0.0.0.0", 8080), agent_dir=None, proxmox_dir=None, providers=None,
          tick_s=INTERVAL_S, clock=time.time):
    cfg = Path(config_dir)
    errs = check_dir(cfg)
    if errs:
        raise SystemExit("invalid config: " + "; ".join(errs))
    pdoc, fast = yaml.safe_load((cfg / "pools.yml").read_text()), yaml.safe_load((cfg / "machines.yml").read_text()).get("fast") or []
    pools = pdoc["pools"]
    tokens = {p.name: p.read_text().strip() for p in Path(token_dir).iterdir() if p.is_file() and not p.name.startswith(".")}
    if not tokens:
        raise SystemExit(f"no project tokens in {token_dir}")
    providers = providers or build_providers(pools, fast, agent_dir, proxmox_dir, pdoc.get("elastic_budget"))
    leases = Leases(Store(db), clock, pdoc.get("kinds"))
    for m in fast:
        if leases.s.one("SELECT 1 FROM machines WHERE name=?", m["name"]) is None:
            leases.add_machine(m["name"])
    sweep = getattr(providers.get("elastic"), "sweep", None)
    if sweep is not None:   # design: elastic VMs with no lease are destroyed on start
        try:
            sweep({r["name"] for r in leases.s.all("SELECT name FROM machines WHERE tier='elastic' AND state='leased'")})
        except Exception:
            log.exception("start sweep of elastic VMs failed")
    monitor, lock = Monitor(leases, providers, pools, clock), threading.RLock()

    def sleep_unlocked(s):   # a waiting lease request must not hold the lock: heartbeats still have to get through
        lock.release()
        try:
            time.sleep(s)
        finally:
            lock.acquire()

    router = Router(leases, monitor, providers, pools, sleep=sleep_unlocked)
    server = make_server(leases, Auth(tokens, pools), {}, addr, router=router, monitor=monitor, lock=lock)
    return Broker(server, leases, monitor, lock, tick_s)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    env = os.environ
    setup_ssh(env.get("BROKER_SSH_DIR", "/run/broker-ssh"))
    b = build(env.get("BROKER_CONFIG", "/app/config"), env.get("BROKER_TOKEN_DIR", "/run/broker-tokens"),
              env.get("BROKER_DB", "/data/broker.db"), ("0.0.0.0", int(env.get("BROKER_PORT", "8080"))),
              agent_dir=env.get("BROKER_AGENT_DIR", "/run/broker-agent"),
              proxmox_dir=env.get("BROKER_PROXMOX_DIR", "/run/broker-proxmox"), tick_s=float(env.get("BROKER_TICK_S", INTERVAL_S)))
    signal.signal(signal.SIGTERM, lambda *_: b.stop())
    b.run()
