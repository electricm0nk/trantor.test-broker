"""Routing: the fastest free, healthy, allowed machine; wait for a fast slot when asked; start one on a miss."""
import time


class Router:
    def __init__(self, leases, monitor, providers, pools, sleep=time.sleep, clock=time.monotonic):
        """providers: {tier: Provider}. `pools` is config/pools.yml `pools`."""
        self.L, self.mon, self.providers, self.pools, self.sleep, self.clock = leases, monitor, providers, pools, sleep, clock

    def _view(self):
        rows = {r["name"]: r for r in self.L.s.all("SELECT name, tier, state FROM machines")}
        return [(m, rows[m.name]["state"]) for p in self.providers.values() for m in p.machines() if m.name in rows]

    def _free_healthy(self, pools, tier):
        cands = sorted((m for m, st in self._view() if st == "free" and m.tier == tier and m.pool in pools),
                       key=lambda m: m.name)
        for m in cands:
            if self.mon.check_now(m).ok:   # a failing machine is quarantined here and skipped
                return m
        return None

    def _fast_coming(self, pools):
        """A fast slot of an allowed pool that is busy or resetting will be free again soon."""
        return any(m.tier == "fast" and st in ("leased", "dirty", "resetting", "checking") and m.pool in pools
                   for m, st in self._view())

    def _start(self, pools):
        """(starting?) Boot a blank fast slot on the first asked pool's image, else create an elastic machine."""
        blank = next((m for m, st in self._view() if m.tier == "fast" and st == "free" and m.pool is None), None)
        if blank is not None and self.mon.start_image(blank, self.pools[pools[0]]["image"]):
            return True
        elastic = self.providers.get("elastic")
        if any(m.tier == "elastic" and st == "resetting" and m.pool in pools for m, st in self._view()):
            return True   # one is already booting for this pool; do not stampede the budget
        if elastic is not None:
            try:
                m = elastic.create(pools[0])
            except (NotImplementedError, RuntimeError):   # no elastic support, budget spent, fence unconfirmed
                return False
            self.L.add_machine(m.name, "elastic", "resetting")
            return True
        return False

    def pick(self, pools, prefer="fast", wait=0):
        """Returns (machine, starting). (None, True) means 409 starting; (None, False) means 409 nothing to start."""
        deadline = self.clock() + (wait or 0)
        while True:
            m = self._free_healthy(pools, "fast")
            if m is not None:
                return m, False
            if prefer == "fast" and wait and self._fast_coming(pools) and self.clock() < deadline:
                self.sleep(1)
                self.mon.tick()
                continue
            break
        m = self._free_healthy(pools, "elastic")
        if m is not None:
            return m, False
        return None, self._start(pools)
