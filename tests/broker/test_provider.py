from pathlib import Path

import pytest

from broker.health import PROBE_SCRIPT, ssh_probe
from broker.providers import Busy, Machine
from broker.providers.terminus import TerminusProvider
from tests.broker.fakes import FakeAgent

ROWS = [{"name": "test-01", "host": "10.0.0.8", "ssh_port": 2222, "slot": "test-01"},
        {"name": "test-02", "host": "10.0.0.8", "ssh_port": 2223, "slot": "test-02"}]
POOLS = {"codex": {"image": "codex", "marker": "rustc --version"}}
GOOD = {"free_gb": 50, "write_ok": True, "stale_sync": False, "marker_ok": True}


@pytest.fixture
def agent():
    return FakeAgent()


def provider(agent, **kw):
    return TerminusProvider(agent.url, agent.token, ROWS, POOLS, **kw)


def test_provider_lists_machines_with_the_image_each_slot_holds(agent):
    ms = provider(agent).machines()
    assert [(m.name, m.pool, m.tier) for m in ms] == [("test-01", "codex", "fast"), ("test-02", None, "fast")]


def test_provider_reset_sends_image_and_blank_as_null(agent):
    p = provider(agent)
    m = p.machines()[0]
    assert p.reset(m, "codex") == "j1" and p.reset(m, None) == "j1"
    assert [c[2] for c in agent.calls if c[0] == "POST"] == [{"image": "codex"}, {"image": None}]
    assert p.job("j1")["state"] == "done"


def test_provider_busy_agent_raises_busy_and_wrong_token_is_an_error(agent):
    p = provider(agent)
    agent.busy = True
    with pytest.raises(Busy):
        p.reset(p.machines()[0], "codex")
    with pytest.raises(RuntimeError, match="401"):
        TerminusProvider(agent.url, "wrong", ROWS, POOLS).machines()


def test_provider_health_blank_slot_is_ok_when_off_and_bad_when_running(agent):
    p = provider(agent)
    blank = p.machines()[1]
    assert p.health(blank).ok
    agent.guests[1]["running"] = True
    assert p.health(blank).failed == ("running",)


def test_provider_health_runs_probe_only_after_the_banner_answers(agent):
    seen = []
    p = provider(agent, banner=lambda h, port: False, probe=lambda m, mk: seen.append(mk))
    assert p.health(p.machines()[0]).failed == ("banner",) and seen == []
    p = provider(agent, banner=lambda h, port: True, probe=lambda m, mk: GOOD)
    assert p.health(p.machines()[0]).ok


def test_provider_ssh_probe_runs_one_fixed_script_with_the_pool_marker():
    class R:
        returncode, stdout = 0, "avail_kb=52428800\nwrite_ok=1\nstale_sync=0\nmarker_ok=1\n"
    calls = []
    m = Machine("test-01", "fast", "codex", "10.0.0.8", 2222, "test-01")
    obs = ssh_probe(m, "rustc --version", run=lambda argv, **kw: calls.append(argv) or R)
    assert obs == GOOD and calls[0][-1] == PROBE_SCRIPT.format(marker="rustc --version")
    assert "BatchMode=yes" in calls[0] and "2222" in calls[0]


def _keydir(tmp_path, mode):
    d = tmp_path / "ssh"
    d.mkdir()
    (d / "private_key").write_text("k\n")
    (d / "private_key").chmod(mode)
    (d / "known_hosts").write_text("h\n")
    return d


def test_ssh_probe_uses_the_mounted_key_and_does_not_pin_host_keys(tmp_path):
    from broker import health
    d = _keydir(tmp_path, 0o400)
    health.setup_ssh(d)
    class R:
        returncode, stdout = 0, "avail_kb=52428800\nwrite_ok=1\nstale_sync=0\nmarker_ok=1\n"
    calls = []
    m = Machine("test-01", "fast", "codex", "10.0.0.8", 2222, "test-01")
    try:
        ssh_probe(m, "x", run=lambda argv, **kw: calls.append(argv) or R)
    finally:
        health.setup_ssh(tmp_path / "absent")
    a = calls[0]
    assert a[a.index("-i") + 1] == str(d / "private_key")
    for o in ("UserKnownHostsFile=/dev/null", "StrictHostKeyChecking=no", "BatchMode=yes", "IdentitiesOnly=yes"):   # a reset changes the host key
        assert o in a


def test_setup_ssh_copies_an_open_key_to_a_private_file_and_warns_when_absent(tmp_path, caplog):
    from broker import health
    d = _keydir(tmp_path, 0o644)
    try:
        health.setup_ssh(d)
        key = health._SSH["key"]
        assert key != str(d / "private_key") and Path(key).read_text() == "k\n" and (Path(key).stat().st_mode & 0o077) == 0
        caplog.clear()
        health.setup_ssh(tmp_path / "absent")
        assert health._SSH is None and "no ssh key" in caplog.text
    finally:
        health.setup_ssh(tmp_path / "absent")


def test_guest_login_user_is_ubuntu_by_default_or_the_pool_setting_and_the_probe_uses_it():
    a = FakeAgent()
    ms = provider(a).machines()
    assert {m.user for m in ms} == {"ubuntu"}
    p = TerminusProvider(a.url, a.token, ROWS, {"codex": {**POOLS["codex"], "guest_user": "tester"}})
    assert p.machines()[0].user == "tester"
    calls = []
    class R:
        returncode, stdout = 0, "avail_kb=52428800\nwrite_ok=1\nstale_sync=0\nmarker_ok=1\n"
    ssh_probe(p.machines()[0], "x", run=lambda argv, **kw: calls.append(argv) or R)
    assert "tester@10.0.0.8" in calls[0]
    ssh_probe(ms[0], "x", run=lambda argv, **kw: calls.append(argv) or R)
    assert "ubuntu@10.0.0.8" in calls[1]


def test_provider_health_image_that_is_no_pool_is_unhealthy_not_an_error(agent):
    m = Machine("test-01", "fast", "codex-tools", "10.0.0.8", 2222, "test-01")
    assert provider(agent).health(m).failed == ("image",)


def test_provider_a_guest_that_is_off_is_a_blank_slot_even_with_a_disk(agent):
    agent.guests[0]["running"] = False   # the agent still names the image of the disk it kept
    off = provider(agent).machines()[0]
    assert off.pool is None and provider(agent).health(off).ok
