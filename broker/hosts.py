"""Temporary-host registry: POST|PUT|DELETE /hosts, 90 s heartbeat expiry, drain, and speed scoring per image.

A host is approved by name in config/machines.yml `temporary_hosts` with the sha256 of its host token (the token itself
lives in Vault, never in the repo). Each joined slot is a machine of tier "temporary" in the lease store.
"""
import hashlib
import hmac
import re
import statistics
from collections import defaultdict

from broker.leases import TTL_S

SIZE = re.compile(r"^\d+x\d+$")
DEFAULT_MAX_SLOTS = 3


class Hosts:
    def __init__(self, leases, approved):
        """approved: config/machines.yml `temporary_hosts` rows."""
        self.L, self.approved = leases, {h["name"]: h for h in approved or []}
        self.joined = {}                     # name -> {"seen", "draining", "machines"}; lost on a broker restart (host re-joins)
        self.ssh = {}                        # machine name -> {host, ssh_port, user}, the answer for a granted machine
        self.runs = defaultdict(list)        # (host, image) -> seconds of finished runs

    def name_for(self, bearer):
        """The approved host that owns this bearer token, or None. Compares every hash in constant time."""
        got = hashlib.sha256((bearer or "").removeprefix("Bearer ").strip().encode()).hexdigest()
        found = None
        for name, h in self.approved.items():
            if hmac.compare_digest(got, h["token_sha256"]):
                found = name
        return found

    def _live_leases(self, machines):
        q = ",".join("?" * len(machines))
        return self.L.s.all(f"SELECT * FROM leases WHERE ended IS NULL AND machine IN ({q})", *machines) if machines else []

    def join(self, name, slots, size):
        cfg = self.approved[name]
        if name in self.joined:
            return 409, {"error": "already joined"}
        if not isinstance(slots, int) or not 1 <= slots <= cfg.get("max_slots", DEFAULT_MAX_SLOTS):
            return 400, {"error": "slots out of range"}
        if not isinstance(size, str) or not SIZE.match(size):
            return 400, {"error": "size must look like 4x16"}
        machines = [f"{name}-{i + 1}" for i in range(slots)]
        for i, m in enumerate(machines):
            self.L.s.run("DELETE FROM machines WHERE name=?", m)   # a stale row from an earlier join
            self.L.add_machine(m, "temporary", "free")
            self.ssh[m] = {"host": cfg["host"], "ssh_port": cfg["ssh_port_base"] + i, "user": cfg.get("user", "vm-runner")}
        self.joined[name] = {"seen": self.L.clock(), "draining": False, "machines": machines}
        return 200, {"heartbeat": 30, "ttl": TTL_S, "machines": machines}

    def heartbeat(self, name, draining=False):
        h = self.joined.get(name)
        if h is None:
            return 404, {"error": "not joined"}   # dropped or never joined: the agent ends
        h["seen"] = self.L.clock()
        h["draining"] = h["draining"] or bool(draining)
        if h["draining"]:
            self._remove_idle(h)
        return 200, {"leases": len(self._live_leases(h["machines"])), "draining": h["draining"]}

    def _remove_idle(self, h):
        """Drop machines nobody holds: free ones so no new lease lands, dirty ones once their lease ended."""
        for m in list(h["machines"]):
            if self.L.state(m) in ("free", "dirty"):
                self.L.s.run("DELETE FROM machines WHERE name=?", m)
                self.ssh.pop(m, None)
                h["machines"].remove(m)

    def leave(self, name, reason="host-left"):
        h = self.joined.pop(name, None)
        if h is None:
            return 404, {"error": "not joined"}
        now = self.L.clock()
        for row in self._live_leases(h["machines"]):
            self.L._end(row, reason, now)
        for m in h["machines"]:
            self.L.s.run("DELETE FROM machines WHERE name=?", m)
            self.ssh.pop(m, None)
        return 200, {}

    def sweep(self):
        """Drop every host with no heartbeat for 90 s and end its leases; returns the host names dropped."""
        now, dropped = self.L.clock(), []
        for name, h in list(self.joined.items()):
            if now - h["seen"] >= TTL_S:
                self.leave(name, "host-lost")
                dropped.append(name)
        return dropped

    def record_run(self, host, image, seconds):
        self.runs[(host, image)].append(seconds)

    def order(self, image, hosts):
        """Hosts fastest first for this image (median seconds). A host with no run yet scores the median of the others, so a
        newcomer is neither first nor last; with no data at all the order stays as given."""
        med = {h: statistics.median(self.runs[(h, image)]) for h in hosts if self.runs.get((h, image))}
        fill = statistics.median(med.values()) if med else 0
        return sorted(hosts, key=lambda h: med.get(h, fill))


def handle(hosts, method, parts, bearer, req):
    """Route /hosts calls. parts = ["hosts"] or ["hosts", name]. Returns (code, body). Host tokens are not project tokens."""
    name = hosts.name_for(bearer)
    if parts[:1] != ["hosts"] or len(parts) > 2:
        return 404, {"error": "not found"}
    target = parts[1] if len(parts) == 2 else req.get("name")
    if name is None:
        # an unapproved name is refused outright; a known name with a wrong token is unauthorized
        return (401 if target in hosts.approved or not target else 403), {"error": "unauthorized"}
    if target != name:
        return 403, {"error": "host not approved"}
    hosts.sweep()
    if method == "POST" and len(parts) == 1:
        return hosts.join(name, req.get("slots"), req.get("size"))
    if method == "PUT" and len(parts) == 2:
        return hosts.heartbeat(name, req.get("draining"))
    if method == "DELETE" and len(parts) == 2:
        return hosts.leave(name)
    return 404, {"error": "not found"}
