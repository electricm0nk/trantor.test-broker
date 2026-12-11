
from broker.health import Monitor
from broker.leases import Leases
from broker.providers import Health, Machine, Provider
from broker.routing import Router
from broker.store import Store
from tests.broker.fakes import FakeProvider
from tests.broker.test_leases import Clock

POOLS = {"codex": {"image": "codex", "idle_min": 15}, "fourdogs": {"image": "fourdogs", "idle_min": 10}}


class Elastic(Provider):
    def __init__(self):
        self.made = []

    def machines(self):
        return [Machine(n, "elastic", "codex", "10.0.1.1", 22, n) for n in self.made]

    def health(self, m):
        return Health(True)

    def create(self, pool):
        self.made.append("vm-1")
        return self.machines()[-1]


def build(slots, elastic=None):
    c, p = Clock(), FakeProvider(slots)
    L = Leases(Store(), c)
    for n in slots:
        L.add_machine(n)
    provs = {"fast": p, **({"elastic": elastic} if elastic else {})}
    mon = Monitor(L, provs, POOLS, c)
    ticks = []
    r = Router(L, mon, provs, POOLS, sleep=lambda s: ticks.append(s) or setattr(c, "t", c.t + s), clock=c)
    return L, c, p, mon, r, ticks


def test_routing_gives_the_first_free_healthy_machine_of_an_allowed_pool():
    _L, _c, _p, _mon, r, _ = build({"m1": "fourdogs", "m2": "codex", "m3": "codex"})
    m, starting = r.pick(["codex"])
    assert (m.name, starting) == ("m2", False)


def test_routing_skips_an_unhealthy_machine_and_quarantines_it():
    L, _c, p, _mon, r, _ = build({"m1": "codex", "m2": "codex"})
    p.health_ok["m1"] = False
    m, _ = r.pick(["codex"])
    assert m.name == "m2" and L.state("m1") == "quarantine" and p.resets == [("m1", "codex")]


def test_routing_never_returns_a_quarantined_machine():
    L, _c, p, _mon, r, _ = build({"m1": "codex"})
    p.health_ok["m1"] = False
    assert r.pick(["codex"]) == (None, False)
    assert L.state("m1") == "quarantine"


def test_routing_blank_slot_is_started_and_the_answer_is_starting():
    L, _c, p, _mon, r, _ = build({"m1": None})
    assert r.pick(["codex"]) == (None, True)
    assert p.resets == [("m1", "codex")] and L.state("m1") == "resetting"


def test_routing_nothing_to_start_answers_not_starting():
    _L, _c, _p, _mon, r, _ = build({"m1": "fourdogs"})
    assert r.pick(["codex"]) == (None, False)


def test_routing_prefer_fast_with_wait_waits_for_a_busy_fast_slot():
    L, _c, _p, _mon, r, ticks = build({"m1": "codex"}, Elastic())
    lid = L.grant("m1", "cargo-test")
    L.release(lid)                                  # dirty: a reset is coming
    m, starting = r.pick(["codex"], "fast", wait=30)
    assert ticks and m is None and starting is True   # waited, never freed in the fake: gave up, started an elastic


def test_routing_prefer_fast_wait_returns_the_fast_slot_once_it_is_free():
    L, _c, p, mon, r, ticks = build({"m1": "codex"})
    L.release(L.grant("m1", "cargo-test"))
    orig = mon.tick

    def tick():
        p.finish()
        orig()
    mon.tick = tick
    m, starting = r.pick(["codex"], "fast", wait=60)
    assert m.name == "m1" and not starting and len(ticks) <= 4


def test_routing_without_wait_uses_free_elastic_over_waiting():
    el = Elastic()
    el.made.append("vm-0")
    L, _c, _p, _mon, r, ticks = build({"m1": "codex"}, el)
    L.add_machine("vm-0", "elastic")
    L.grant("m1", "cargo-test")               # the only fast slot is leased
    m, _starting = r.pick(["codex"], "fast", wait=0)
    assert m.name == "vm-0" and not ticks


def test_routing_elastic_provider_that_cannot_create_means_not_starting():
    class NoCreate(Provider):
        def machines(self):
            return []
    _L, _c, _p, _mon, r, _ = build({"m1": "fourdogs"}, NoCreate())
    assert r.pick(["codex"]) == (None, False)
