import subprocess
import threading
import time

import pytest

from broker.api import make_server
from broker.auth import Auth
from broker.leases import Leases
from broker.store import Store
from lease import lab_lease

FAKE_SSH = """#!/bin/sh
# stands in for ssh: drops options and the target, runs the remote command here
while [ $# -gt 0 ]; do
  case "$1" in -p|-o|-l) shift 2;; -*) shift;; *) shift; break;; esac
done
exec sh -c "$*"
"""


@pytest.fixture
def broker(tmp_path, monkeypatch):
    L = Leases(Store(str(tmp_path / "b.db")), time.time)
    L.add_machine("m1")
    beats = []
    real = L.heartbeat
    L.heartbeat = lambda lid, out=None: (beats.append(lid), real(lid, out))[1]
    srv = make_server(L, Auth({"codex": "tok-1"}, {"codex": {"projects": ["codex"]}}),
                      {"m1": {"host": "10.0.0.8", "ssh_port": 2222}}, ("127.0.0.1", 0))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    ssh = tmp_path / "fakessh"
    ssh.write_text(FAKE_SSH)
    ssh.chmod(0o755)
    repo = tmp_path / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    (repo / "marker.txt").write_text("from the tree\n")
    git = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run([*git, "commit", "-qm", "x"], cwd=repo, check=True)
    monkeypatch.chdir(repo)
    monkeypatch.setenv("LAB_LEASE_TOKEN", "tok-1")
    monkeypatch.setenv("LAB_LEASE_SSH", str(ssh))
    monkeypatch.setenv("LAB_LEASE_HEARTBEAT", "0.1")
    monkeypatch.setenv("LAB_LEASE_URL", f"http://127.0.0.1:{srv.server_port}")
    yield L, beats
    srv.shutdown()


def test_run_sends_tree_streams_output_returns_exit_and_releases(broker, capfd):
    L, beats = broker
    rc = lab_lease.main(["run", "--image", "codex", "--kind", "unit", "--", "sh", "-c", "cat marker.txt; sleep 0.5; exit 7"])
    out = capfd.readouterr().out
    assert rc == 7 and "from the tree" in out
    row = L.s.one("SELECT * FROM leases")
    assert row["end_reason"] == "release" and row["project"] == "codex" and row["kind"] == "unit"
    assert len(beats) >= 2  # the heartbeat ran while the command did


def test_no_broker_answer_runs_locally(monkeypatch, capfd):
    monkeypatch.setenv("LAB_LEASE_URL", "http://127.0.0.1:9")  # nothing listens
    t = time.time()
    rc = lab_lease.main(["run", "--image", "codex", "--", "sh", "-c", "echo local; exit 3"])
    assert rc == 3 and "local" in capfd.readouterr().out and time.time() - t < lab_lease.TIMEOUT_S + 1


def test_no_free_machine_runs_locally(broker, capfd):
    L, _ = broker
    L.set_state("m1", "leased")
    assert lab_lease.main(["run", "--image", "codex", "--", "echo", "hi"]) == 0
    assert "hi" in capfd.readouterr().out and L.s.one("SELECT 1 FROM leases") is None


def test_status_prints_machines(broker, capsys):
    assert lab_lease.main(["status"]) == 0
    assert "m1" in capsys.readouterr().out


def test_no_local_with_no_machine_runs_nothing_and_exits_75(broker, capfd):
    L, _ = broker
    L.set_state("m1", "leased")
    assert lab_lease.main(["run", "--image", "codex", "--no-local", "--", "echo", "hi"]) == 75
    out = capfd.readouterr()
    assert "hi" not in out.out and "lab-lease: no machine" in out.err


def test_wait_keeps_asking_until_a_machine_is_free(broker, capfd, monkeypatch):
    L, _ = broker
    L.set_state("m1", "leased")
    monkeypatch.setattr(lab_lease, "RETRY_S", 0.01)
    real, asked = lab_lease.call, []

    def call(method, path, body=None, **kw):
        if path == "/lease" and method == "POST":
            asked.append(body["wait"])
            if len(asked) == 3:   # the holder lets go before the third ask
                L.s.run("UPDATE machines SET state='free' WHERE name='m1'")
        return real(method, path, body, **kw)

    monkeypatch.setattr(lab_lease, "call", call)
    assert lab_lease.main(["run", "--image", "codex", "--wait", "10", "--no-local", "--", "echo", "hi"]) == 0
    assert len(asked) == 3 and L.s.one("SELECT 1 FROM leases") is not None   # a lease, not a local run
