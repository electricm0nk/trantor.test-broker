import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from agent.join import FenceFailed, Joiner, fence_check, main

HOST_TOKEN = "host-token-for-tests"


class FakeBroker:
    """A real local HTTP server that records host-registry calls."""

    def __init__(self):
        self.calls, self.leases, self.status = [], 0, {}
        outer = self

        class H(BaseHTTPRequestHandler):
            def handle_any(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or "null")
                outer.calls.append((self.command, self.path, self.headers.get("Authorization"), body))
                code = outer.status.get(self.command, 200)
                data = json.dumps({"leases": outer.leases}).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_POST = do_PUT = do_DELETE = handle_any

            def log_message(self, *a):
                pass

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"


@pytest.fixture
def broker():
    b = FakeBroker()
    yield b
    b.httpd.shutdown()
    b.httpd.server_close()


class Net:
    """Fake network: `reachable` is the set of addresses a connect succeeds to; `dns` toggles name lookup."""

    def __init__(self, reachable=("1.1.1.1",), dns=True):
        self.reachable, self.dns = set(reachable), dns

    def connect(self, host, port, timeout):
        if host not in self.reachable:
            raise OSError("refused")

    def resolve(self, name, port=None):
        if not self.dns:
            raise OSError("no dns")


def check(net):
    return fence_check(connect=net.connect, resolve=net.resolve)


def joiner(broker, net=None, **kw):
    net = net or Net()
    sleeps = []
    j = Joiner(broker.url, "laptop-1", HOST_TOKEN, 2, "4x16", fence=lambda: check(net),
               sleep=sleeps.append, **kw)
    j.sleeps = sleeps
    return j


# fence self-check: each path
def test_fence_passes_when_private_refused_and_internet_works():
    check(Net())


@pytest.mark.parametrize("addr", ["192.168.1.1", "10.0.0.1", "172.16.0.1", "100.100.100.100", "169.254.169.254"])
def test_fence_refuses_each_reachable_blocked_range(addr):
    with pytest.raises(FenceFailed, match=addr):
        check(Net(reachable=("1.1.1.1", addr)))


def test_fence_fails_without_dns():
    with pytest.raises(FenceFailed, match="DNS"):
        check(Net(dns=False))


def test_fence_fails_without_internet():
    with pytest.raises(FenceFailed, match="internet"):
        check(Net(reachable=()))


def test_join_refused_when_fence_fails_and_broker_never_called(broker):
    j = joiner(broker, Net(reachable=("1.1.1.1", "10.0.0.1")))
    with pytest.raises(FenceFailed):
        j.join()
    assert broker.calls == []


# join and heartbeat
def test_join_posts_hosts_with_token_slots_and_size(broker):
    joiner(broker).join()
    assert broker.calls == [("POST", "/hosts", f"Bearer {HOST_TOKEN}",
                             {"name": "laptop-1", "slots": 2, "size": "4x16"})]


def test_join_heartbeats_every_30s_with_put(broker):
    j = joiner(broker)
    j.join()
    j.beat_n(3)
    assert [c[:2] for c in broker.calls[1:]] == [("PUT", "/hosts/laptop-1")] * 3
    assert j.sleeps == [30, 30, 30]
    assert all(c[2] == f"Bearer {HOST_TOKEN}" for c in broker.calls)


def test_join_exits_when_broker_dropped_the_host(broker):
    j = joiner(broker)
    j.join()
    broker.status["PUT"] = 410
    with pytest.raises(SystemExit) as e:
        j.beat_n(1)
    assert e.value.code == 1


def test_join_survives_a_broker_outage_between_beats(broker):
    j = joiner(broker)
    j.join()
    broker.status["PUT"] = 503
    j.beat_n(2)  # broker's 90 s expiry decides; the agent keeps trying


# drain
def test_drain_stops_new_leases_waits_for_running_then_leaves(broker):
    broker.leases = 2
    j = joiner(broker)
    j.join()
    seen = []

    def sleep(s):
        seen.append(s)
        broker.leases = 0 if len(seen) == 2 else 1

    j.sleep = sleep
    j.drain()
    puts = [c for c in broker.calls if c[0] == "PUT"]
    assert puts and all(c[3] == {"draining": True} for c in puts)
    assert len(puts) == 3  # 2 -> 1 -> 0
    assert broker.calls[-1][:2] == ("DELETE", "/hosts/laptop-1")
    assert [c[0] for c in broker.calls].count("DELETE") == 1


def test_drain_with_no_leases_leaves_at_once(broker):
    j = joiner(broker)
    j.join()
    j.drain()
    assert [c[0] for c in broker.calls] == ["POST", "PUT", "DELETE"]


def test_drain_marker_file_makes_the_join_loop_drain(broker, tmp_path):
    marker = tmp_path / "drain"
    j = joiner(broker, drain_file=marker)
    j.join()
    marker.touch()
    j.run()
    assert [c[0] for c in broker.calls][-1] == "DELETE"
    assert not marker.exists()


def test_drain_command_writes_the_marker(tmp_path, capsys):
    assert main(["drain", "--state-dir", str(tmp_path)]) == 0
    assert (tmp_path / "drain").exists()


def test_join_command_exits_2_on_failed_fence(broker, tmp_path, monkeypatch):
    tok = tmp_path / "tok"
    tok.write_text(HOST_TOKEN + "\n")
    monkeypatch.setenv("LAB_TEST_AGENT_HOST_TOKEN_FILE", str(tok))
    monkeypatch.setattr("agent.join.fence_check", lambda: (_ for _ in ()).throw(FenceFailed("10.0.0.1 reachable")))
    rc = main(["join", "--broker", broker.url, "--name", "laptop-1", "--slots", "2", "--size", "4x16",
               "--state-dir", str(tmp_path)])
    assert rc == 2 and broker.calls == []
