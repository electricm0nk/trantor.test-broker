import pytest

from broker.health import Monitor, evaluate, parse_probe
from broker.leases import Leases
from broker.store import Store
from tests.broker.fakes import FakeProvider
from tests.broker.test_leases import Clock

GOOD = {"free_gb": 50.0, "write_ok": True, "stale_sync": False, "marker_ok": True}
POOLS = {"codex": {"image": "codex", "idle_min": 15}, "tripbinder": {"image": "tripbinder", "idle_min": 10}}


@pytest.mark.parametrize("change,failed", [
    ({}, ()), ({"free_gb": 9.9}, ("disk",)), ({"write_ok": False}, ("write",)),
    ({"stale_sync": True}, ("stale_sync",)), ({"marker_ok": False}, ("marker",)),
    ({"free_gb": 1, "marker_ok": False}, ("disk", "marker")),
])
def test_health_checks_report_each_failure_in_order(change, failed):
    assert evaluate(True, {**GOOD, **change}).failed == failed


def test_health_no_banner_or_failed_ssh_is_unhealthy():
    assert evaluate(False, None).failed == ("banner",) and evaluate(True, None).failed == ("ssh_command",)


def test_health_free_disk_is_read_in_gb_from_kb():
    assert parse_probe("avail_kb=10485760\nwrite_ok=1\nstale_sync=0\nmarker_ok=1")["free_gb"] == 10.0


@pytest.fixture
def env():
    c, p = Clock(), FakeProvider({"m1": "codex", "m2": "tripbinder"})
    L = Leases(Store(), c)
    L.add_machine("m1"), L.add_machine("m2")
    return L, c, p, Monitor(L, {"fast": p}, POOLS, c)


def settle(mon, p, n=4):
    for _ in range(n):
        p.finish()
        mon.tick()


def test_health_release_resets_then_checks_then_frees(env):
    L, _c, p, mon = env
    lid = L.grant("m1", "cargo-test")
    L.release(lid)
    mon.tick()
    assert L.state("m1") == "resetting" and p.resets == [("m1", "codex")]
    mon.tick()
    assert L.state("m1") == "resetting"   # job still running
    p.finish(), mon.tick()
    assert L.state("m1") == "checking"
    mon.tick()
    assert L.state("m1") == "free"


def test_quarantine_failed_free_check_sends_machine_out_and_resets_once(env):
    L, c, p, mon = env
    p.health_ok["m1"] = False
    mon.tick()                       # first tick records free_since
    c.t += 61
    mon.tick()
    assert L.state("m1") == "quarantine" and p.resets == [("m1", "codex")]
    p.finish(), mon.tick()
    assert L.state("m1") == "checking"
    mon.tick()                       # still failing after its one reset
    assert L.state("m1") == "quarantine"
    mon.tick(), mon.tick()
    assert L.state("m1") == "quarantine" and len(p.resets) == 1   # no second reset: it stays out


def test_quarantine_recovers_when_the_reset_fixes_it(env):
    L, c, p, mon = env
    p.health_ok["m1"] = False
    mon.tick()
    c.t += 61
    mon.tick()
    p.health_ok["m1"] = True
    settle(mon, p)
    assert L.state("m1") == "free"


def test_quarantine_reported_sync_failure_quarantines_and_resets(env):
    L, _c, p, mon = env
    L.release(L.grant("m1", "cargo-test"))
    mon.report_sync_failed("m1")
    assert L.state("m1") == "quarantine" and p.resets == [("m1", "codex")]


def test_health_busy_provider_leaves_the_machine_dirty_for_the_next_tick(env):
    L, _c, p, mon = env
    L.release(L.grant("m1", "cargo-test"))
    p.busy = True
    mon.tick()
    assert L.state("m1") == "dirty"
    p.busy = False
    mon.tick()
    assert L.state("m1") == "resetting"


def test_idle_fast_slot_goes_blank_after_15_min_and_10_for_tripbinder(env):
    L, c, p, mon = env
    mon.tick()
    c.t += 10 * 60
    mon.tick()
    assert p.resets == [("m2", None)]             # tripbinder: 10 min
    assert L.state("m1") == "free"
    c.t += 5 * 60
    mon.tick()
    assert ("m1", None) in p.resets and L.state("m1") == "resetting"   # codex: 15 min


def test_idle_blank_slot_is_checked_then_free_and_not_reset_again(env):
    L, c, p, mon = env
    mon.tick()
    c.t += 15 * 60
    mon.tick()
    settle(mon, p)
    assert L.state("m1") == "free" and p.pool["m1"] is None
    n = len(p.resets)
    c.t += 3600
    mon.tick()
    assert len(p.resets) == n


def test_idle_leased_machine_is_never_shut_off(env):
    L, c, p, mon = env
    L.grant("m1", "cargo-test")
    c.t += 80
    L.heartbeat(next(iter(L.s.all("SELECT id FROM leases")))["id"])
    mon.tick()
    assert ("m1", None) not in p.resets


def test_health_elastic_provider_down_does_not_fail_the_round(env):
    L, _c, _p, mon = env

    class Down(FakeProvider):
        def machines(self):
            raise OSError("proxmox unreachable")

    mon.providers["elastic"] = Down({})
    L.release(L.grant("m1", "cargo-test"))
    mon.tick()   # must not raise
    assert L.state("m1") == "resetting"


def test_quarantine_machine_comes_back_after_a_restart_when_healthy_without_a_second_reset(env):
    L, c, p, mon = env
    p.health_ok["m1"] = False
    mon.tick()
    c.t += 61
    mon.tick()
    assert L.state("m1") == "quarantine" and len(p.resets) == 1
    p.finish()
    mon = Monitor(L, {"fast": p}, POOLS, c)   # broker restart: the reset job id is lost
    c.t += 61
    mon.tick(), mon.tick()
    assert L.state("m1") == "quarantine"       # still bad: stays out
    p.health_ok["m1"] = True
    c.t += 61
    mon.tick(), mon.tick()
    assert L.state("m1") == "free" and len(p.resets) == 1
