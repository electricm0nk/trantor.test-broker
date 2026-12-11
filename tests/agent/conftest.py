"""Fake libvirt layer and an agent server fixture. Fakes live here only."""
import socket
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from agent.api import make_handler
from agent.guests import Guests
from agent.metrics import Stats
from agent.resets import Resets

TOKEN = "t0ken-for-tests"


class FakeHost:
    """Stands in for the libvirt layer: per-slot state set by the test."""

    def __init__(self):
        self.up = {"test-01": True, "test-02": False}
        self.free = {"test-01": 41.5, "test-02": 40.0}
        self.images = {"test-01": "codex-20261210-abc1234.qcow2", "test-02": None}
        self.mem = {"test-01": 7.25, "test-02": 0.0}
        self.disk = {"test-01": 3.5, "test-02": 0.0}
        self.cpu = 0.25
        self.calls, self.fail_on = [], None
        self.gate = threading.Event()
        self.gate.set()

    def running(self, slot): return self.up[slot]
    def overlay_free_gb(self, slot): return self.free[slot]
    def image(self, slot): return self.images[slot]
    def memory_gib(self, slot): return self.mem[slot]
    def overlay_used_gb(self, slot): return self.disk[slot]
    def host_cpu_busy(self): return self.cpu

    # reset operations: recorded; a test can hold the reset open (gate) or make a step fail (fail_on)
    def _step(self, *call):
        self.calls.append(call)
        self.gate.wait(5)
        if self.fail_on == call[0]:
            raise RuntimeError(f"{call[0]} failed")

    def power_off(self, slot):
        self._step("power_off", slot)
        self.up[slot] = False

    def recreate_overlay(self, slot, image):
        self._step("recreate_overlay", slot, image)
        self.images[slot] = image

    def start(self, slot):
        self._step("start", slot)
        self.up[slot] = True


@pytest.fixture
def ssh_banner_port():
    """A real local listener that speaks an SSH banner, so ssh_ok is tested without faking sockets."""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(5)

    def serve():
        while True:
            try:
                c, _ = s.accept()
            except OSError:
                return
            c.sendall(b"SSH-2.0-OpenSSH_9.6\r\n")
            c.close()

    threading.Thread(target=serve, daemon=True).start()
    yield s.getsockname()[1]
    s.close()


@pytest.fixture
def closed_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture
def host():
    return FakeHost()


@pytest.fixture
def stats():
    return Stats()


@pytest.fixture
def lock_path(tmp_path):
    return tmp_path / "deploy.lock"


ssh_ok = {}


@pytest.fixture(autouse=True)
def _ssh_answers():
    ssh_ok.clear()
    yield ssh_ok


@pytest.fixture
def server(host, stats, lock_path, ssh_banner_port, closed_port):
    slots = [
        {"slot": "test-01", "ssh_host": "127.0.0.1", "ssh_port": ssh_banner_port},
        {"slot": "test-02", "ssh_host": "127.0.0.1", "ssh_port": closed_port},
    ]
    guests = Guests(host, slots, lock_path, stats)
    resets = Resets(host, ["test-01", "test-02"], ["codex-a.qcow2", "codex-b.qcow2"], lock_path, stats,
                    lambda slot: ssh_ok.get("v", True))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(guests, stats, TOKEN, resets))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    yield base
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture
def token():
    return TOKEN


@pytest.fixture
def call():
    def do(base, path, token=TOKEN, method="GET", body=None):
        req = urllib.request.Request(base + path, method=method, data=body)
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode()
    return do
