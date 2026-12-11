"""Prometheus text for /metrics; counts come from the lease store so a restart loses nothing but refusals."""
from collections import Counter


class Metrics:
    def __init__(self, store):
        self.s, self.refusals = store, Counter()

    def refuse(self, project):
        self.refusals[project] += 1

    def render(self):
        out = []

        def emit(name, labels, value):
            lab = ",".join(f'{k}="{v}"' for k, v in labels.items())
            out.append(f"{name}{{{lab}}} {value}")

        for r in self.s.all("SELECT project, tier, COUNT(*) n FROM leases GROUP BY project, tier"):
            emit("broker_grants_total", {"project": r["project"], "tier": r["tier"]}, r["n"])
        for p, n in self.refusals.items():
            emit("broker_refusals_total", {"project": p}, n)
        for r in self.s.all("SELECT end_reason, COUNT(*) n FROM leases WHERE ended IS NOT NULL GROUP BY end_reason"):
            emit("broker_lease_ends_total", {"reason": r["end_reason"]}, r["n"])
        for r in self.s.all("SELECT kind, tier, SUM(seconds) t FROM durations GROUP BY kind, tier"):
            emit("broker_lease_seconds_total", {"kind": r["kind"], "tier": r["tier"]}, r["t"])
        for r in self.s.all("SELECT tier, state, COUNT(*) n FROM machines GROUP BY tier, state"):
            emit("broker_machines", {"tier": r["tier"], "state": r["state"]}, r["n"])
        return "\n".join(out) + "\n"
