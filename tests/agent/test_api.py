import fcntl
import json

import pytest


@pytest.mark.parametrize("path", ["/guests", "/metrics", "/jobs/x"])
@pytest.mark.parametrize("bad", [None, "wrong", "t0ken-for-tests" + "x"])
def test_no_or_bad_token_is_401(call, server, path, bad):
    assert call(server, path, token=bad)[0] == 401


def test_guests_without_token_is_401_even_for_unknown_paths(call, server):
    assert call(server, "/nope", token=None)[0] == 401


def test_unknown_path_with_token_is_404(call, server):
    assert call(server, "/nope")[0] == 404


def test_guests_lists_every_field(call, server):
    code, body = call(server, "/guests")
    assert code == 200
    g = {x["slot"]: x for x in json.loads(body)}
    assert g["test-01"] == {
        "slot": "test-01", "running": True, "ssh_ok": True, "overlay_free_gb": 41.5,
        "image": "codex-20261210-abc1234.qcow2", "reset_running": False, "deploy_lock": False,
    }
    assert g["test-02"]["running"] is False
    assert g["test-02"]["ssh_ok"] is False
    assert g["test-02"]["image"] is None


def test_deploy_lock_held_is_reported(call, server, lock_path):
    lock_path.touch()
    with open(lock_path) as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        g = json.loads(call(server, "/guests")[1])
    assert all(x["deploy_lock"] for x in g)
    assert not any(x["deploy_lock"] for x in json.loads(call(server, "/guests")[1]))


def test_reset_running_is_reported(call, server, stats):
    stats.reset_started("test-01")
    g = {x["slot"]: x for x in json.loads(call(server, "/guests")[1])}
    assert g["test-01"]["reset_running"] is True
    assert g["test-02"]["reset_running"] is False


def test_metrics_text(call, server, stats):
    stats.reset_started("test-01")
    stats.reset_finished("test-01", 42.5)
    code, body = call(server, "/metrics")
    assert code == 200
    lines = body.splitlines()
    assert 'lab_test_agent_guest_running{slot="test-01"} 1' in lines
    assert 'lab_test_agent_guest_running{slot="test-02"} 0' in lines
    assert 'lab_test_agent_resets_total{slot="test-01"} 1' in lines
    assert 'lab_test_agent_reset_seconds_total{slot="test-01"} 42.5' in lines
    assert "lab_test_agent_host_cpu_busy_ratio 0.25" in lines
    assert 'lab_test_agent_guest_memory_peak_gib{slot="test-01"} 7.25' in lines
    assert 'lab_test_agent_guest_disk_peak_gib{slot="test-01"} 3.5' in lines


def test_peaks_keep_the_maximum(call, server, host):
    call(server, "/metrics")
    host.mem["test-01"] = 2.0
    body = call(server, "/metrics")[1]
    assert 'lab_test_agent_guest_memory_peak_gib{slot="test-01"} 7.25' in body.splitlines()
