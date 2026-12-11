"""Join mode for temporary hosts: `python -m agent.join join|drain`. Outbound calls only; runs no caller command."""
import argparse
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BEAT_S = 30
DRAIN_POLL_S = 10
# One address per range a test machine must not reach: private (RFC 1918), tailnet (CGNAT), link-local.
BLOCKED = ["10.0.0.1", "172.16.0.1", "192.168.1.1", "100.100.100.100", "169.254.169.254"]
INTERNET = "1.1.1.1"


class FenceFailed(Exception):
    pass


def _connect(host, port, timeout):
    socket.create_connection((host, port), timeout).close()


def fence_check(connect=_connect, resolve=socket.getaddrinfo, blocked=BLOCKED):
    """Raise FenceFailed unless DNS and internet work and every blocked range is refused."""
    try:
        resolve("example.com", 443)
    except OSError as e:
        raise FenceFailed(f"DNS does not work: {e}")
    try:
        connect(INTERNET, 443, 5)
    except OSError as e:
        raise FenceFailed(f"internet does not work: {e}")
    for addr in blocked:
        try:
            connect(addr, 443, 3)
        except OSError:
            continue
        raise FenceFailed(f"{addr} is reachable; the fence is open")


class Joiner:
    def __init__(self, broker, name, token, slots, size, fence=fence_check, sleep=time.sleep, drain_file=None):
        self.broker, self.name, self.token = broker.rstrip("/"), name, token
        self.slots, self.size, self.fence, self.sleep = slots, size, fence, sleep
        self.drain_file = Path(drain_file) if drain_file else None

    def _call(self, method, path, body=None):
        req = urllib.request.Request(self.broker + path, method=method, data=json.dumps(body).encode() if body is not None else None)
        req.add_header("Authorization", f"Bearer {self.token}")
        req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read() or "{}")

    def join(self):
        self.fence()  # refuse before the broker is ever called
        self._call("POST", "/hosts", {"name": self.name, "slots": self.slots, "size": self.size})

    def _beat(self, body=None):
        """One heartbeat; returns the reply, or None on a transient failure (the broker's 90 s expiry decides)."""
        try:
            return self._call("PUT", f"/hosts/{self.name}", body or {})
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 404, 410):
                sys.exit(1)  # the broker dropped or refuses this host
        except OSError:
            pass
        return None

    def beat_n(self, n):
        for _ in range(n):
            self._beat()
            self.sleep(BEAT_S)

    def drain(self):
        """No new leases (draining flag on every beat), wait for running ones, then leave."""
        while True:
            r = self._beat({"draining": True})
            if r is not None and not r.get("leases"):
                break
            self.sleep(DRAIN_POLL_S)
        try:
            self._call("DELETE", f"/hosts/{self.name}")
        except urllib.error.HTTPError as e:
            if e.code not in (404, 410):  # already dropped is fine
                raise

    def run(self):
        while True:
            if self.drain_file and self.drain_file.exists():
                self.drain_file.unlink()
                return self.drain()
            self._beat()
            self.sleep(BEAT_S)


def main(argv=None):
    """join: token from the file named by LAB_TEST_AGENT_HOST_TOKEN_FILE. drain: asks the running join to drain."""
    p = argparse.ArgumentParser(prog="lab-test-agent")
    sub = p.add_subparsers(dest="cmd", required=True)
    j = sub.add_parser("join")
    j.add_argument("--broker", required=True)
    j.add_argument("--name", required=True)
    j.add_argument("--slots", type=int, required=True)
    j.add_argument("--size", required=True)
    for s in (j, sub.add_parser("drain")):
        s.add_argument("--state-dir", default=os.environ.get("XDG_RUNTIME_DIR", "/tmp"))
    a = p.parse_args(argv)
    marker = Path(a.state_dir) / "drain"
    if a.cmd == "drain":
        marker.touch()
        return 0
    token = Path(os.environ["LAB_TEST_AGENT_HOST_TOKEN_FILE"]).read_text().strip()
    marker.unlink(missing_ok=True)  # a stale marker from an earlier run must not drain a fresh join
    joiner = Joiner(a.broker, a.name, token, a.slots, a.size, fence=fence_check, drain_file=marker)
    try:
        joiner.join()
    except FenceFailed as e:
        print(f"refusing to join: {e}", file=sys.stderr)
        return 2
    joiner.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
