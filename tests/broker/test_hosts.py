import hashlib

from broker.hosts import Hosts, handle
from broker.leases import Gone, Leases
from broker.store import Store
from tests.broker.test_leases import Clock

TOKEN = "laptop-secret"
APPROVED = [{"name": "laptop-1", "host": "100.64.0.9", "ssh_port_base": 2300, "max_slots": 2,
             "token_sha256": hashlib.sha256(TOKEN.encode()).hexdigest()}]


def build():
    c = Clock()
    L = Leases(Store(), c)
    return L, c, Hosts(L, APPROVED)


def call(h, method, path, body=None, token=TOKEN):
    return handle(h, method, path.strip("/").split("/"), f"Bearer {token}", body or {})


def join(h, slots=2):
    return call(h, "POST", "/hosts", {"name": "laptop-1", "slots": slots, "size": "4x16"})


def test_host_unknown_name_is_refused_and_registers_nothing():
    L, _c, h = build()
    code, _ = call(h, "POST", "/hosts", {"name": "stranger", "slots": 1, "size": "4x16"})
    assert code == 403 and L.s.all("SELECT * FROM machines") == []


def test_host_wrong_token_is_401_and_another_hosts_token_cannot_speak_for_it():
    _L, _c, h = build()
    assert call(h, "POST", "/hosts", {"name": "laptop-1", "slots": 1, "size": "4x16"}, token="nope")[0] == 401
    assert handle(h, "POST", ["hosts"], None, {"name": "laptop-1", "slots": 1, "size": "4x16"})[0] == 401


def test_host_join_registers_slots_as_free_machines_with_ssh_ports():
    L, _c, h = build()
    code, _ = join(h)
    assert code == 200
    assert [(r["name"], r["state"], r["tier"]) for r in L.s.all("SELECT * FROM machines ORDER BY name")] == [
        ("laptop-1-1", "free", "temporary"), ("laptop-1-2", "free", "temporary")]
    assert h.ssh["laptop-1-2"] == {"host": "100.64.0.9", "ssh_port": 2301, "user": "vm-runner"}


def test_host_join_validates_slots_and_size_and_refuses_a_second_join():
    _L, _c, h = build()
    assert join(h, slots=3)[0] == 400                      # over max_slots
    assert call(h, "POST", "/hosts", {"name": "laptop-1", "slots": 1, "size": "big"})[0] == 400
    assert join(h)[0] == 200 and join(h)[0] == 409


def test_host_heartbeat_reports_running_leases():
    L, _c, h = build()
    join(h)
    L.grant("laptop-1-1", "other")
    assert call(h, "PUT", "/hosts/laptop-1") == (200, {"leases": 1, "draining": False})


def test_host_expiry_after_90s_drops_machines_and_ends_leases():
    L, c, h = build()
    join(h)
    lid = L.grant("laptop-1-1", "other")
    c.t += 89
    assert h.sweep() == []
    call(h, "PUT", "/hosts/laptop-1")        # a heartbeat restarts the 90 s
    c.t += 89
    assert h.sweep() == []
    c.t += 2
    assert h.sweep() == ["laptop-1"]
    assert L.s.all("SELECT * FROM machines") == []
    assert L.s.one("SELECT end_reason FROM leases WHERE id=?", lid)["end_reason"] == "host-lost"
    try:
        L.heartbeat(lid)
        raise AssertionError("lease should be ended")
    except Gone:
        pass
    assert call(h, "PUT", "/hosts/laptop-1")[0] == 404   # the agent sees it was dropped


def test_host_drain_stops_new_leases_keeps_running_and_leaves_when_empty():
    L, _c, h = build()
    join(h)
    lid = L.grant("laptop-1-1", "other")
    assert call(h, "PUT", "/hosts/laptop-1", {"draining": True}) == (200, {"leases": 1, "draining": True})
    free = [r["name"] for r in L.s.all("SELECT name FROM machines WHERE state='free'")]
    assert free == []                                    # the idle slot no longer offered
    L.release(lid)
    assert call(h, "PUT", "/hosts/laptop-1", {"draining": True}) == (200, {"leases": 0, "draining": True})
    assert call(h, "DELETE", "/hosts/laptop-1")[0] == 200
    assert L.s.all("SELECT * FROM machines") == []


def test_host_delete_with_running_lease_ends_it():
    L, _c, h = build()
    join(h)
    lid = L.grant("laptop-1-1", "other")
    assert call(h, "DELETE", "/hosts/laptop-1")[0] == 200
    assert L.s.one("SELECT end_reason FROM leases WHERE id=?", lid)["end_reason"] == "host-left"


def test_host_scoring_uses_measured_seconds_per_image_so_a_slow_host_is_last():
    _L, _c, h = build()
    for _ in range(3):
        h.record_run("terminus", "codex", 100)
        h.record_run("laptop-1", "codex", 300)
    h.record_run("laptop-1", "fourdogs", 40)
    h.record_run("terminus", "fourdogs", 60)
    assert h.order("codex", ["laptop-1", "terminus"]) == ["terminus", "laptop-1"]
    assert h.order("fourdogs", ["terminus", "laptop-1"]) == ["laptop-1", "terminus"]   # per image, not per host
    assert h.order("tripbinder", ["laptop-1", "terminus"]) == ["laptop-1", "terminus"]  # no data: stable
