"""Lease state machine: heartbeat expiry, fencing, per-kind caps, one extension, daily p99 relearning."""
import math
import uuid

HEARTBEAT_S = 30
TTL_S = 90
WARN_AT = 0.8
OUTPUT_WINDOW_S = 300
FLOOR_S = 600
UNKNOWN_KIND_S = 1500
DAY_S = 86400
SEED_CAPS = {"cargo-test": 1500, "desktop-npm": 600, "build": 900, "verify": 9000, "other": 1500}

STATES = ("free", "leased", "dirty", "resetting", "checking", "quarantine")
TRANSITIONS = {
    ("free", "leased"), ("leased", "dirty"), ("dirty", "resetting"), ("resetting", "checking"),
    ("checking", "free"), ("checking", "quarantine"), ("quarantine", "checking"),
    ("free", "resetting"),  # idle shut-off to blank
}


class Gone(Exception):
    """The lease has ended: the caller gets HTTP 410 and nothing changes."""


class Refused(Exception):
    """Wrong machine state, unknown id, or an extension that is not allowed (HTTP 409)."""


def p99(values):
    s = sorted(values)
    return s[max(0, math.ceil(0.99 * len(s)) - 1)]


class Leases:
    def __init__(self, store, clock, seed_caps=None):
        self.s, self.clock = store, clock
        self.seed_caps = SEED_CAPS if seed_caps is None else seed_caps   # pools.yml `kinds`

    def add_machine(self, name, tier="fast", state="free"):
        self.s.run("INSERT INTO machines VALUES (?,?,?)", name, tier, state)

    def state(self, name):
        return self.s.one("SELECT state FROM machines WHERE name=?", name)["state"]

    def set_state(self, name, new):
        if (self.state(name), new) not in TRANSITIONS:
            raise Refused(f"{name}: {self.state(name)} -> {new}")
        self.s.run("UPDATE machines SET state=? WHERE name=?", new, name)

    def cap(self, kind, tier):
        row = self.s.one("SELECT seconds FROM caps WHERE kind=? AND tier=?", kind, tier)
        return row["seconds"] if row else self.seed_caps.get(kind, UNKNOWN_KIND_S)

    def grant(self, machine, kind, holder=None, project=None):
        m = self.s.one("SELECT tier FROM machines WHERE name=?", machine)
        if m is None:
            raise Refused(f"unknown machine {machine}")
        self.set_state(machine, "leased")
        now, lid, cap = self.clock(), uuid.uuid4().hex, self.cap(kind, m["tier"])
        self.s.run("INSERT INTO leases (id,machine,kind,tier,holder,project,started,expires,cap)"
                   " VALUES (?,?,?,?,?,?,?,?,?)", lid, machine, kind, m["tier"], holder, project, now, now + TTL_S, cap)
        return lid

    def _live(self, lid):
        """Return the lease row if live; end it (expiry or cap) and raise Gone if it ran out; Gone if ended."""
        row = self.s.one("SELECT * FROM leases WHERE id=?", lid)
        if row is None:
            raise Refused("unknown lease")
        if row["ended"] is not None:
            raise Gone(lid)
        now = self.clock()
        if now >= row["expires"]:
            self._end(row, "expiry", now)
        elif now - row["started"] >= row["cap"]:
            self._end(row, "cap", now)
        else:
            return row
        raise Gone(lid)

    def _end(self, row, reason, now):
        self.s.run("UPDATE leases SET ended=?, end_reason=? WHERE id=?", now, reason, row["id"])
        self.s.run("UPDATE machines SET state='dirty' WHERE name=?", row["machine"])
        if reason == "release":  # only runs that finished on their own say how long the kind takes
            self.s.run("INSERT INTO durations VALUES (?,?,?)", row["kind"], row["tier"], now - row["started"])

    def heartbeat(self, lid, output_at=None):
        row = self._live(lid)
        now = self.clock()
        warn = now - row["started"] >= WARN_AT * row["cap"]
        self.s.run("UPDATE leases SET expires=?, warned=?, output_at=COALESCE(?, output_at) WHERE id=?",
                   now + TTL_S, int(warn or row["warned"]), output_at, lid)
        return {"expires": now + TTL_S, "warn": warn}

    def release(self, lid):
        self._end(self._live(lid), "release", self.clock())

    def extend(self, lid):
        row = self._live(lid)
        out = row["output_at"]
        if row["extended"] or out is None or self.clock() - out > OUTPUT_WINDOW_S:
            raise Refused("extension needs output in the last 5 min and is allowed once")
        self.s.run("UPDATE leases SET cap=cap*2, extended=1, warned=0 WHERE id=?", lid)
        return {"cap": row["cap"] * 2}

    def sweep(self):
        """Periodic pass: end every lease whose heartbeat or cap has run out. Returns the ids ended."""
        ended = []
        for row in self.s.all("SELECT id FROM leases WHERE ended IS NULL"):
            try:
                self._live(row["id"])
            except Gone:
                ended.append(row["id"])
        return ended

    def recompute_caps(self):
        """cap = 1.5 x p99 of finished runs per kind and tier, floor 10 min."""
        for r in self.s.all("SELECT DISTINCT kind, tier FROM durations"):
            vals = [d["seconds"] for d in self.s.all(
                "SELECT seconds FROM durations WHERE kind=? AND tier=?", r["kind"], r["tier"])]
            self.s.run("INSERT OR REPLACE INTO caps VALUES (?,?,?)", r["kind"], r["tier"],
                       max(FLOOR_S, 1.5 * p99(vals)))

    def daily_job(self):
        """Run recompute_caps at most once a day; returns whether it ran."""
        now, last = self.clock(), self.s.one("SELECT value FROM meta WHERE key='p99_last'")
        if last and now - last["value"] < DAY_S:
            return False
        self.recompute_caps()
        self.s.run("INSERT OR REPLACE INTO meta VALUES ('p99_last', ?)", now)
        return True
