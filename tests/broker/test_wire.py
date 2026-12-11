"""The broker process wired end to end: config, providers, routing, the timer loop, SIGTERM."""
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
import yaml

from broker.__main__ import build, build_providers
from broker.providers import Health, Machine, Provider
from tests.broker.fakes import FakeAgent, FakeProvider

ROOT = Path(__file__).resolve().parents[2]
TOKEN = "tok-codex-wire-test"
PROBE = "avail_kb=20971520\nwrite_ok=1\nstale_sync=0\nmarker_ok=1\n"


def call(base, method, path, body=None):
    req = urllib.request.Request(base + path, method=method, data=json.dumps(body or {}).encode(),
                                 headers={"Authorization": f"Bearer {TOKEN}"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def banner_server():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen()

    def serve():
        while True:
            try:
                c, _ = s.accept()
            except OSError:
                return
            c.sendall(b"SSH-2.0-fake\r\n")
            c.close()
    threading.Thread(target=serve, daemon=True).start()
    return s


def write_config(tmp, port1, port2, kinds=None):
    cfg = tmp / "config"
    shutil.copytree(ROOT / "config", cfg)
    (cfg / "machines.yml").write_text(yaml.safe_dump({"fast": [
        {"name": "test-01", "host": "127.0.0.1", "ssh_port": port1, "slot": "test-01", "vcpu": 4, "gib": 16},
        {"name": "test-02", "host": "127.0.0.1", "ssh_port": port2, "slot": "test-02", "vcpu": 4, "gib": 16}]}))
    if kinds:
        pools = yaml.safe_load((cfg / "pools.yml").read_text())
        pools["kinds"] = kinds
        (cfg / "pools.yml").write_text(yaml.safe_dump(pools))
    return cfg


def creds(tmp, agent_url):
    tok = tmp / "tok"
    tok.mkdir()
    (tok / "codex").write_text(TOKEN + "\n")
    ag = tmp / "agent"
    ag.mkdir()
    (ag / "token").write_text("agent-token\n")
    (ag / "url").write_text(agent_url + "\n")
    return tok, ag


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def process(tmp_path):
    """The real `python -m broker` on a free port: real TerminusProvider against a fake agent over HTTP,
    a fake ssh banner, and a fake `ssh` binary on PATH."""
    agent, b1, b2 = FakeAgent(), banner_server(), banner_server()
    cfg = write_config(tmp_path, b1.getsockname()[1], b2.getsockname()[1])
    tok, ag = creds(tmp_path, agent.url)
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (bindir / "ssh").write_text(f"#!/bin/sh\ncat <<'EOF'\n{PROBE}EOF\n")
    (bindir / "ssh").chmod(0o755)
    port = free_port()
    env = {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}", "PYTHONPATH": str(ROOT), "BROKER_CONFIG": str(cfg),
           "BROKER_TOKEN_DIR": str(tok), "BROKER_AGENT_DIR": str(ag), "BROKER_PROXMOX_DIR": str(tmp_path / "none"),
           "BROKER_DB": str(tmp_path / "b.db"), "BROKER_PORT": str(port), "BROKER_TICK_S": "0.2"}
    p = subprocess.Popen([sys.executable, "-m", "broker"], env=env, cwd=tmp_path, stderr=subprocess.PIPE, text=True)
    base = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    yield p, base, agent
    if p.poll() is None:
        p.kill()
    p.wait()
    b1.close()
    b2.close()


def test_wire_process_leases_end_to_end_and_the_loop_resets_the_released_machine(process):
    _p, base, agent = process
    code, got = call(base, "POST", "/lease", {"kind": "cargo-test", "holder": "t"})
    assert code == 200 and got["machine"] == "test-01" and got["cap"] == 1500
    assert call(base, "PUT", f"/lease/{got['lease']}")[0] == 200
    assert call(base, "DELETE", f"/lease/{got['lease']}")[0] == 200
    for _ in range(50):   # the timer thread, not a request, resets the dirty machine
        if ("POST", "/guests/test-01/reset", {"image": "codex"}) in agent.calls:
            break
        time.sleep(0.1)
    assert ("POST", "/guests/test-01/reset", {"image": "codex"}) in agent.calls
    for _ in range(50):
        states = {m["name"]: m["state"] for m in call(base, "GET", "/status")[1]["machines"]}
        if states["test-01"] == "free":
            break
        time.sleep(0.1)
    assert states["test-01"] == "free"


def test_wire_sigterm_stops_the_process_cleanly(process):
    p, _base, _agent = process
    p.send_signal(signal.SIGTERM)
    assert p.wait(timeout=10) == 0


def test_wire_refuses_to_start_on_invalid_config(tmp_path):
    cfg = write_config(tmp_path, 1, 2)
    pools = yaml.safe_load((cfg / "pools.yml").read_text())
    pools["pools"]["codex"]["tiers"] = ["warp"]
    (cfg / "pools.yml").write_text(yaml.safe_dump(pools))
    tok, ag = creds(tmp_path, "http://127.0.0.1:1")
    with pytest.raises(SystemExit, match="unknown tier"):
        build(cfg, tok, ":memory:", ("127.0.0.1", 0), agent_dir=ag)


def test_wire_seed_caps_come_from_pools_yml(tmp_path):
    cfg = write_config(tmp_path, 1, 2, kinds={"cargo-test": 123, "other": 456})
    tok, ag = creds(tmp_path, "http://127.0.0.1:1")
    b = build(cfg, tok, ":memory:", ("127.0.0.1", 0), providers={"fast": FakeProvider({"test-01": "codex"})})
    assert b.leases.cap("cargo-test", "fast") == 123 and b.leases.cap("unknown-kind", "fast") == 1500
    b.server.server_close()
    del ag


def test_wire_providers_terminus_needs_credentials_and_proxmox_is_disabled_when_absent(tmp_path):
    cfg = write_config(tmp_path, 1, 2)
    pools = yaml.safe_load((cfg / "pools.yml").read_text())
    machines = yaml.safe_load((cfg / "machines.yml").read_text())["fast"]
    _tok, ag = creds(tmp_path, "http://127.0.0.1:1")
    assert list(build_providers(pools, machines, ag, tmp_path / "absent")) == ["fast"]
    px = tmp_path / "px"
    px.mkdir()
    for k, v in {"token_id": "test-broker@pve!broker", "token_secret": "s", "api_url": "https://pve.invalid:8006/api2/json"}.items():
        (px / k).write_text(v)
    assert list(build_providers(pools, machines, ag, px)) == ["fast", "elastic"]
    with pytest.raises(SystemExit):
        build_providers(pools, machines, tmp_path / "absent", None)


class Elastic(Provider):
    def __init__(self, fail=None):
        self.vms, self.destroyed, self.up, self.fail = [], [], False, fail

    def machines(self):
        return [Machine(n, "elastic", "codex", "10.0.1.1", 22, n) for n in self.vms]

    def health(self, m):
        return Health(self.up, () if self.up else ("banner",))

    def create(self, pool):
        if self.fail:
            raise self.fail
        self.vms.append("tb-codex-9000")
        return self.machines()[-1]

    def destroy(self, m):
        self.destroyed.append(m.name)
        self.vms.remove(m.name)


@pytest.fixture
def inproc(tmp_path):
    cfg = write_config(tmp_path, 1, 2)
    tok, _ = creds(tmp_path, "http://127.0.0.1:1")
    fast, elastic = FakeProvider({"test-01": "codex"}), Elastic()
    b = build(cfg, tok, ":memory:", ("127.0.0.1", 0), providers={"fast": fast, "elastic": elastic})
    threading.Thread(target=b.server.serve_forever, daemon=True).start()
    yield b, f"http://127.0.0.1:{b.server.server_port}", fast, elastic
    b.server.shutdown()


def test_wire_elastic_machine_boots_serves_a_lease_and_is_destroyed_after_release(inproc):
    b, base, fast, elastic = inproc
    fast.health_ok["test-01"] = False        # the only fast slot is unhealthy, so the broker starts an elastic one
    code, got = call(base, "POST", "/lease", {"kind": "build"})
    assert (code, got["starting"]) == (409, True) and elastic.vms == ["tb-codex-9000"]
    b.tick()                                 # not up yet: stays resetting
    assert call(base, "POST", "/lease", {"kind": "build"})[0] == 409
    elastic.up = True
    b.tick()
    code, got = call(base, "POST", "/lease", {"kind": "build"})
    assert code == 200 and got["machine"] == "tb-codex-9000" and got["tier"] == "elastic"
    assert got["ssh"]["host"] == "10.0.1.1"
    assert call(base, "DELETE", f"/lease/{got['lease']}")[0] == 200
    b.tick()
    assert elastic.destroyed == ["tb-codex-9000"]
    assert [m["name"] for m in call(base, "GET", "/status")[1]["machines"]] == ["test-01", "test-02"]


def test_wire_routing_budget_refusal_is_409_not_500(inproc):
    from broker.providers.proxmox import BudgetExceeded
    _b, base, fast, elastic = inproc
    fast.health_ok["test-01"] = False
    elastic.fail = BudgetExceeded("full")
    code, got = call(base, "POST", "/lease", {"kind": "build"})
    assert code == 409 and got["starting"] is False


def test_wire_client_reported_sync_failure_quarantines_the_released_machine(inproc):
    _b, base, fast, _elastic = inproc
    lid = call(base, "POST", "/lease", {"kind": "cargo-test"})[1]["lease"]
    assert call(base, "DELETE", f"/lease/{lid}", {"sync_failed": True})[0] == 200
    states = {m["name"]: m["state"] for m in call(base, "GET", "/status")[1]["machines"]}
    assert states["test-01"] == "quarantine" and fast.resets == [("test-01", "codex")]


def test_wire_lease_response_uses_the_machine_guest_user(inproc):
    _b, base, _fast, _elastic = inproc
    code, got = call(base, "POST", "/lease", {"kind": "build"})
    assert code == 200 and got["ssh"]["user"] == "ubuntu"
