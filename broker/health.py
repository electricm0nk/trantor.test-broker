"""Health checks (thresholds from the E1.2 findings) and the Monitor that drives resets, quarantine and idle shut-off."""
import logging
import os
import shutil
import socket
import subprocess
import tempfile
from pathlib import Path

from broker.leases import TRANSITIONS
from broker.providers import Busy, Health

log = logging.getLogger("broker.health")
INTERVAL_S = 60
ELASTIC_BOOT_S = 600    # a clone that is not healthy by then is destroyed, so it cannot hold the budget
MIN_FREE_GB = 10        # observed floor: the one classified failure happened under 10 GB (D-1.2-1)
STALE_SYNC_S = 900
BANNER_TIMEOUT_S = 3

# The state table has no direct edge into quarantine from a machine that is not being checked; the monitor adds them.
EXTRA = {("free", "quarantine"), ("dirty", "quarantine")}

PROBE_SCRIPT = (
    # ssh runs this in a non-login shell; the images put their toolchain on PATH in ~/.profile or /etc/profile.d,
    # so load what a login shell loads
    'for f in /etc/profile "$HOME/.profile"; do if [ -f "$f" ]; then . "$f"; fi; done >/dev/null 2>&1;'
    'echo avail_kb=$(df --output=avail -k "$HOME" | tail -1 | tr -d " ");'
    'if dd if=/dev/zero of="$HOME/.broker-probe" bs=1M count=1 2>/dev/null && rm -f "$HOME/.broker-probe";'
    " then echo write_ok=1; else echo write_ok=0; fi;"
    'if [ -n "$(find "$HOME/sync.bundle" -mmin +15 2>/dev/null)" ]; then echo stale_sync=1; else echo stale_sync=0; fi;'
    "if ({marker}) >/dev/null 2>&1; then echo marker_ok=1; else echo marker_ok=0; fi"
)


def banner_ok(host, port, timeout=BANNER_TIMEOUT_S):
    try:
        with socket.create_connection((host, port), timeout) as s:
            s.settimeout(timeout)
            return s.recv(4) == b"SSH-"
    except OSError:
        return False


def parse_probe(text):
    kv = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
    return {"free_gb": int(kv.get("avail_kb", "0") or 0) / 2**20, "write_ok": kv.get("write_ok") == "1",
            "stale_sync": kv.get("stale_sync") == "1", "marker_ok": kv.get("marker_ok") == "1"}


_SSH = None   # {"key", "known_hosts"} once setup_ssh found the mounted files


def setup_ssh(d):
    """Call once at start. Files `private_key` and `known_hosts` in d; absent means the old keyless ssh, with one warning."""
    global _SSH
    key, kh = Path(d) / "private_key", Path(d) / "known_hosts"
    if not (key.is_file() and kh.is_file()):
        _SSH = None
        log.warning("no ssh key and known_hosts in %s: health probes run ssh without a key", d)
        return
    path = str(key)
    if key.stat().st_mode & 0o077:   # ssh refuses a key others can read; a mounted secret may be 0644
        fd, path = tempfile.mkstemp(prefix="broker-ssh-")
        with os.fdopen(fd, "wb") as out, key.open("rb") as src:
            shutil.copyfileobj(src, out)
    _SSH = {"key": path, "known_hosts": str(kh)}


def ssh_probe(m, marker, run=subprocess.run):
    # No host key pinning: every reset gives the guest a new host key, so a pinned list fails the first check after
    # each lease (seen live 2026-12-20). The mounted known_hosts file is no longer read; lab-lease does the same.
    """One fixed remote script per check round; nothing a client sent reaches it. Marker comes from config/pools.yml."""
    keyed = ["-i", _SSH["key"], "-o", "UserKnownHostsFile=/dev/null", "-o", "StrictHostKeyChecking=no",
             "-o", "IdentitiesOnly=yes"] if _SSH else []
    argv = ["ssh", *keyed, "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "-p", str(m.ssh_port), f"{m.user}@{m.host}",
            PROBE_SCRIPT.format(marker=marker)]
    r = run(argv, capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        return None
    return parse_probe(r.stdout)


def evaluate(banner, obs):
    """Checks in the E1.2 order: banner, disk, write probe, stale sync bundle, pool marker."""
    if not banner:
        return Health(False, ("banner",))
    if obs is None:
        return Health(False, ("ssh_command",))
    failed = tuple(n for n, bad in (("disk", obs["free_gb"] < MIN_FREE_GB), ("write", not obs["write_ok"]),
                                    ("stale_sync", obs["stale_sync"]), ("marker", not obs["marker_ok"])) if bad)
    return Health(not failed, failed)


class Monitor:
    """Drives fast-slot machines through the state machine. `tick()` is called every INTERVAL_S by the broker loop."""

    def __init__(self, leases, providers, pools, clock):
        """providers: {tier: Provider}; the state loop drives the fast tier (elastic lifecycle is the proxmox provider's)."""
        self.L, self.providers, self.pools, self.clock = leases, providers, pools, clock
        self.p = providers["fast"]
        # shortcut: job ids live in memory; after a restart a resetting machine goes to checking and health decides.
        self.jobs: dict[str, str] = {}
        self.checked: dict[str, float] = {}

    def _to(self, name, new):
        old = self.L.state(name)
        if (old, new) not in TRANSITIONS | EXTRA:
            raise ValueError(f"{name}: {old} -> {new}")
        self.L.s.run("UPDATE machines SET state=? WHERE name=?", new, name)

    def _meta(self, key, value=None):
        if value is None:
            r = self.L.s.one("SELECT value FROM meta WHERE key=?", key)
            return r["value"] if r else None
        self.L.s.run("INSERT OR REPLACE INTO meta VALUES (?,?)", key, value)

    def _clear(self, key):
        self.L.s.run("DELETE FROM meta WHERE key=?", key)

    def _machine(self, name):
        return next((m for m in self.p.machines() if m.name == name), None)

    def _start_reset(self, m, image, state):
        """Start the reset first; the state only moves once the provider accepted it. False if busy."""
        try:
            self.jobs[m.name] = self.p.reset(m, image)
        except Busy:
            return False
        if state is not None:
            self._to(m.name, state)
        return True

    def check_now(self, m):
        """Health before hand-out and on the 60 s round. A failing free machine goes to quarantine with one reset."""
        h = self.providers[m.tier].health(m)
        self.checked[m.name] = self.clock()
        if not h.ok and m.tier == "fast" and self.L.state(m.name) == "free":
            self.quarantine(m, h.failed)
        return h

    def quarantine(self, m, why=()):
        """Quarantine, then the one reset (a second failure keeps it out; the quarantine alert fires on age)."""
        self._to(m.name, "quarantine")
        self._meta("quarantined_at:" + m.name, self.clock())
        self._clear("free_since:" + m.name)
        if self._meta("quarantine_reset:" + m.name) is None and self._start_reset(m, m.pool, None):
            self._meta("quarantine_reset:" + m.name, 1)

    def report_sync_failed(self, name):
        """The client said its send failed: same path as a failed check, on a machine that is dirty after release."""
        m = self._machine(name)
        if m is not None and self.L.state(name) in ("free", "dirty"):
            self.quarantine(m, ("sync",))

    def start_image(self, m, image):
        """Boot a blank slot on a pool's image for a caller that is waiting; True if the reset was accepted."""
        return self._start_reset(m, image, "resetting")

    def tick(self):
        self.L.sweep()
        now = self.clock()
        by_name = {m.name: m for m in self.p.machines()}
        for r in self.L.s.all("SELECT name, state FROM machines WHERE tier='fast'"):
            m = by_name.get(r["name"])
            if m is not None:
                getattr(self, "_" + r["state"], lambda *_: None)(m, now)
        try:
            self._elastic(now)
        except Exception:   # Proxmox unreachable must not fail the round: the caller's daily job still has to run
            log.exception("elastic round failed")

    def _elastic(self, now):
        """Elastic lifecycle: a booted clone becomes free, a released one is destroyed, idle ones are reaped."""
        el = self.providers.get("elastic")
        if el is None:
            return
        vms = {m.name: m for m in el.machines()}
        for r in self.L.s.all("SELECT name, state FROM machines WHERE tier='elastic'"):
            name, m = r["name"], vms.get(r["name"])
            try:
                if m is None:   # the VM is gone (reaped, or lost across a restart)
                    self.L.s.run("DELETE FROM machines WHERE name=?", name)
                elif r["state"] == "dirty":
                    el.destroy(m)
                    self.L.s.run("DELETE FROM machines WHERE name=?", name)
                elif r["state"] == "resetting":
                    since = self._meta("elastic_started:" + name) or self._meta("elastic_started:" + name, now) or now
                    if el.health(m).ok:
                        self._to(name, "checking")
                        self._to(name, "free")
                        self._clear("elastic_started:" + name)
                    elif now - since >= ELASTIC_BOOT_S:
                        el.destroy(m)
                        self.L.s.run("DELETE FROM machines WHERE name=?", name)
                        self._clear("elastic_started:" + name)
            except Exception:
                log.exception("elastic step failed for %s", name)
        reap = getattr(el, "reap_idle", None)
        if reap is not None:
            leased = {r["name"] for r in self.L.s.all("SELECT name FROM machines WHERE tier='elastic' AND state!='free'")}
            for name in reap(leased):
                self.L.s.run("DELETE FROM machines WHERE name=?", name)

    def _dirty(self, m, now):
        self._start_reset(m, m.pool, "resetting")

    def _job_done(self, m):
        job = self.jobs.get(m.name)
        if job is None:   # lost across a restart: let the health check decide
            return True
        if self.p.job(job)["state"] == "running":
            return False
        del self.jobs[m.name]
        return True

    def _resetting(self, m, now):
        if self._job_done(m):
            self._to(m.name, "checking")

    def _quarantine(self, m, now):
        if m.name in self.jobs:
            if self._job_done(m):
                self._to(m.name, "checking")
        elif now - self.checked.get(m.name, 0) >= INTERVAL_S:
            # No reset is running (it ended and the check failed, or a restart lost the job): look again each
            # round, so a repaired machine comes back by itself. No second reset.
            self.checked[m.name] = now
            if self.p.health(m).ok:
                self._to(m.name, "checking")

    def _checking(self, m, now):
        h = self.p.health(m)
        if h.ok:
            self._to(m.name, "free")
            self._clear("quarantine_reset:" + m.name)
            self._clear("quarantined_at:" + m.name)
            self._meta("free_since:" + m.name, now)
            self.checked[m.name] = now
        else:
            self._to(m.name, "quarantine")
            if self._meta("quarantined_at:" + m.name) is None:
                self._meta("quarantined_at:" + m.name, now)

    def _free(self, m, now):
        idle_min = self.pools.get(m.pool, {}).get("idle_min") if m.pool else None
        since = self._meta("free_since:" + m.name)
        if since is None:
            self._meta("free_since:" + m.name, now)
        elif idle_min is not None and now - since >= idle_min * 60:
            if self._start_reset(m, None, "resetting"):   # blank: powers the guest off (D-3)
                self._clear("free_since:" + m.name)
            return
        if now - self.checked.get(m.name, 0) >= INTERVAL_S:
            self.check_now(m)
