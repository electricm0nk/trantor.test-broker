"""The `terminus` provider: fast slots, reached only through lab-test-agent (four calls, bearer token)."""
import json
import urllib.error
import urllib.request

from broker.health import banner_ok, evaluate, ssh_probe
from broker.providers import Busy, Health, Machine, Provider


class TerminusProvider(Provider):
    def __init__(self, agent_url, token, machines, pools, probe=ssh_probe, banner=banner_ok, timeout=10):
        """machines: config/machines.yml `fast` rows; pools: config/pools.yml `pools`."""
        self.url, self.token, self.rows, self.pools = agent_url.rstrip("/"), token, machines, pools
        self.probe, self.banner, self.timeout = probe, banner, timeout

    def _call(self, method, path, body=None):
        req = urllib.request.Request(self.url + path, method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"Authorization": f"Bearer {self.token}"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 409:
                raise Busy(e.read().decode()[:200]) from None
            raise RuntimeError(f"agent {method} {path} -> {e.code}") from None

    def _guests(self):
        return {g["slot"]: g for g in self._call("GET", "/guests")}

    def _user(self, pool):
        return self.pools.get(pool, {}).get("guest_user", "ubuntu")

    def machines(self):
        guests = self._guests()

        def image(slot):
            # A guest that is off is a blank slot, whatever disk it still has: the agent's blank reset powers the
            # guest off and keeps the old disk, and still names that disk's image (seen live 2026-12-20: both idle
            # slots went to quarantine instead of blank).
            g = guests.get(slot, {})
            return g.get("image") if g.get("running", True) else None
        return [Machine(r["name"], "fast", image(r["slot"]), r["host"], r["ssh_port"], r["slot"],
                        r.get("user") or self._user(image(r["slot"])))
                for r in self.rows]

    def health(self, m):
        if m.pool is None:   # blank slot: healthy when it holds no memory
            running = self._guests()[m.slot]["running"]
            return Health(not running, ("running",) if running else ())
        if m.pool not in self.pools:   # the agent named an image that is no pool: unhealthy, not a crash of the round
            return Health(False, ("image",))
        ok_banner = self.banner(m.host, m.ssh_port)
        obs = self.probe(m, self.pools[m.pool]["marker"]) if ok_banner else None
        return evaluate(ok_banner, obs)

    def reset(self, m, image):
        return self._call("POST", f"/guests/{m.slot}/reset", {"image": image})["job"]

    def job(self, job_id):
        return self._call("GET", f"/jobs/{job_id}")
