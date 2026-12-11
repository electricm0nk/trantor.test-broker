"""Guest inventory. `Virsh` is the real libvirt layer: fixed argument lists, no caller input in any command."""
import fcntl
import json
import os
import shutil
import socket
import subprocess
from pathlib import Path

URI = "qemu:///session"


def _run(argv):
    return subprocess.run(argv, capture_output=True, text=True, timeout=10, check=False).stdout


class Virsh:
    def __init__(self, overlay_dir, run=_run, proc_stat="/proc/stat"):
        self.dir = Path(overlay_dir)
        self.run = run
        self.proc_stat = proc_stat
        self._cpu = None

    def _overlay(self, slot):
        return self.dir / f"{slot}.qcow2"

    def running(self, slot):
        return self.run(["virsh", "-c", URI, "domstate", slot]).strip() == "running"

    def memory_gib(self, slot):
        if not self.running(slot):
            return 0.0
        for line in self.run(["virsh", "-c", URI, "dommemstat", slot]).splitlines():
            k, _, v = line.partition(" ")
            if k == "rss":
                return int(v) / 1024 / 1024
        return 0.0

    def image(self, slot):
        p = self._overlay(slot)
        if not p.exists():
            return None
        backing = json.loads(self.run(["qemu-img", "info", "--output=json", str(p)]) or "{}")
        b = backing.get("backing-filename")
        return os.path.basename(b) if b else None

    def overlay_free_gb(self, slot):
        return round(shutil.disk_usage(self.dir).free / 2**30, 2)

    def overlay_used_gb(self, slot):
        p = self._overlay(slot)
        return os.stat(p).st_blocks * 512 / 2**30 if p.exists() else 0.0

    def host_cpu_busy(self):
        """Busy share of all users since the previous call (since boot on the first call)."""
        f = [int(x) for x in Path(self.proc_stat).read_text().splitlines()[0].split()[1:]]
        idle, total = f[3] + f[4], sum(f)
        prev, self._cpu = self._cpu, (idle, total)
        if prev is None:
            return 1 - idle / total
        di, dt = idle - prev[0], total - prev[1]
        return 1 - di / dt if dt else 0.0


def ssh_answers(host, port, timeout=2.0):
    try:
        with socket.create_connection((host, port), timeout=timeout) as s:
            return s.recv(4) == b"SSH-"
    except OSError:
        return False


def lock_held(path):
    try:
        with open(path) as f:
            try:
                fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
            fcntl.flock(f, fcntl.LOCK_UN)
    except FileNotFoundError:
        pass
    return False


class Guests:
    def __init__(self, host, slots, lock_path, stats):
        self.host, self.slots, self.lock_path, self.stats = host, slots, lock_path, stats

    def names(self):
        return [s["slot"] for s in self.slots]

    def list(self):
        held = lock_held(self.lock_path)
        return [
            {
                "slot": s["slot"],
                "running": self.host.running(s["slot"]),
                "ssh_ok": ssh_answers(s["ssh_host"], s["ssh_port"]),
                "overlay_free_gb": self.host.overlay_free_gb(s["slot"]),
                "image": self.host.image(s["slot"]),
                "reset_running": self.stats.reset_running(s["slot"]),
                "deploy_lock": held,
            }
            for s in self.slots
        ]
