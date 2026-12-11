import pytest

from broker.leases import Gone, Leases, Refused
from broker.store import Store


class Clock:
    t = 1000.0

    def __call__(self):
        return self.t


def run_for(L, c, lid, secs):
    end = c.t + secs
    while c.t + 30 < end:
        c.t += 30
        L.heartbeat(lid)
    c.t = end


@pytest.fixture
def env():
    c = Clock()
    L = Leases(Store(), c)
    L.add_machine("m1")
    return L, c


def test_lease_states_walk_the_machine_cycle(env):
    L, _ = env
    lid = L.grant("m1", "cargo-test")
    assert L.state("m1") == "leased"
    L.release(lid)
    assert L.state("m1") == "dirty"
    for s in ("resetting", "checking", "free"):
        L.set_state("m1", s)
    L.grant("m1", "cargo-test")
    with pytest.raises(Refused):  # already leased
        L.grant("m1", "cargo-test")


def test_lease_quarantine_path_and_bad_transition(env):
    L, _ = env
    with pytest.raises(Refused):
        L.set_state("m1", "dirty")
    for s in ("leased", "dirty", "resetting", "checking", "quarantine", "checking", "quarantine"):
        L.set_state("m1", s)


def test_expiry_heartbeat_keeps_alive_then_90s_silence_ends(env):
    L, c = env
    lid = L.grant("m1", "cargo-test")
    for _ in range(5):
        c.t += 30
        L.heartbeat(lid)
    c.t += 89
    L.heartbeat(lid)  # 89 s of silence is still alive
    c.t += 90
    with pytest.raises(Gone):
        L.heartbeat(lid)
    assert L.state("m1") == "dirty"


def test_expiry_sweep_ends_silent_lease(env):
    L, c = env
    lid = L.grant("m1", "cargo-test")
    c.t += 89
    assert L.sweep() == []
    c.t += 1
    assert L.sweep() == [lid]
    assert L.state("m1") == "dirty"


def test_fence_410_on_ended_lease_changes_nothing(env):
    L, _ = env
    lid = L.grant("m1", "cargo-test")
    L.release(lid)
    before = L.s.one("SELECT * FROM leases WHERE id=?", lid)["ended"]
    for call in (L.heartbeat, L.release, L.extend):
        with pytest.raises(Gone):
            call(lid)
    L.set_state("m1", "resetting")  # the machine moved on; a late call must not touch it
    with pytest.raises(Gone):
        L.release(lid)
    assert L.state("m1") == "resetting"
    assert L.s.one("SELECT * FROM leases WHERE id=?", lid)["ended"] == before


@pytest.mark.parametrize("kind,cap", [("cargo-test", 1500), ("desktop-npm", 600), ("build", 900),
                                       ("verify", 9000), ("other", 1500), ("mystery", 1500)])
def test_cap_seed_table(env, kind, cap):
    L, c = env
    lid = L.grant("m1", kind)
    assert L.s.one("SELECT cap FROM leases WHERE id=?", lid)["cap"] == cap
    t0 = c.t
    while c.t - t0 < cap - 30:
        c.t += 30
        L.heartbeat(lid)
    c.t = t0 + cap
    with pytest.raises(Gone):
        L.heartbeat(lid)
    assert L.s.one("SELECT end_reason FROM leases WHERE id=?", lid)["end_reason"] == "cap"


def test_cap_warning_at_80_percent(env):
    L, c = env
    lid = L.grant("m1", "desktop-npm")  # 600 s
    run_for(L, c, lid, 479)
    assert L.heartbeat(lid)["warn"] is False
    c.t += 1
    assert L.heartbeat(lid)["warn"] is True


def test_cap_one_extension_needs_recent_output(env):
    L, c = env
    lid = L.grant("m1", "desktop-npm")
    c.t += 30
    L.heartbeat(lid)
    with pytest.raises(Refused):  # no output yet
        L.extend(lid)
    c.t += 30
    L.heartbeat(lid, output_at=c.t - 400)
    with pytest.raises(Refused):  # output older than 5 min
        L.extend(lid)
    L.heartbeat(lid, output_at=c.t - 10)
    assert L.extend(lid) == {"cap": 1200}
    with pytest.raises(Refused):  # only once
        L.extend(lid)
    run_for(L, c, lid, 540)  # past the old cap
    L.heartbeat(lid)  # still alive


def test_p99_cap_is_1_5x_with_10_min_floor_per_kind_and_tier(env):
    L, c = env
    L.add_machine("e1", tier="elastic")
    for secs in [100] * 99 + [800]:  # p99 of 100 values is the 99th = 100
        lid = L.grant("m1", "cargo-test")
        run_for(L, c, lid, secs)
        L.release(lid)
        for s in ("resetting", "checking", "free"):
            L.set_state("m1", s)
    for secs in [1200] * 10:
        lid = L.grant("e1", "cargo-test")
        run_for(L, c, lid, secs)
        L.release(lid)
        for s in ("resetting", "checking", "free"):
            L.set_state("e1", s)
    L.recompute_caps()
    assert L.cap("cargo-test", "fast") == 600  # 1.5 * 100 = 150 -> floor
    assert L.cap("cargo-test", "elastic") == 1800  # 1.5 * 1200
    assert L.cap("build", "fast") == 900  # no data -> seed


def test_p99_daily_job_runs_once_a_day(env):
    L, c = env
    assert L.daily_job() is True
    c.t += 86399
    assert L.daily_job() is False
    c.t += 1
    assert L.daily_job() is True


def test_p99_new_grant_uses_learned_cap(env):
    L, c = env
    for _ in range(3):
        lid = L.grant("m1", "verify")
        run_for(L, c, lid, 7200)
        L.release(lid)
        for s in ("resetting", "checking", "free"):
            L.set_state("m1", s)
    L.daily_job()
    lid = L.grant("m1", "verify")
    assert L.s.one("SELECT cap FROM leases WHERE id=?", lid)["cap"] == 10800
