"""Guest inventory. `Virsh` is the real libvirt layer: fixed argument lists, no caller input in any command."""
import fcntl
import json
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

URI = "qemu:///session"


def _run(argv):
    return subprocess.run(argv, capture_output=True, text=True, timeout=10, check=False).stdout


def _do(argv):
    """Run a command that must succeed; the error carries the command name and its stderr, never the environment."""
    r = subprocess.run(argv, capture_output=True, text=True, timeout=120, check=False)
    if r.returncode:
        raise RuntimeError(f"{argv[0]} failed ({r.returncode}): {r.stderr.strip()[:200]}")


class Virsh:
    def __init__(self, overlay_dir, run=_run, proc_stat="/proc/stat", image_dir=None, do=_do, images=None, slots=None):
        """images: approved name -> backing file path (relative to image_dir); slots: slot -> {disk, size_gib}."""
        self.dir = Path(overlay_dir)
        self.images, self.slots = images, slots or {}
        self.run, self.do = run, do
        self.image_dir = Path(image_dir) if image_dir else None
        self.proc_stat = proc_stat
        self._cpu = None

    def _overlay(self, slot):
        return self.dir / self.slots.get(slot, {}).get("disk", f"{slot}.qcow2")

    def _backing(self, image):
        return (self.image_dir or Path()) / (self.images[image] if self.images else image)

    def running(self, slot):
        return self.run(["virsh", "-c", URI, "domstate", slot]).strip() == "running"

    def power_off(self, slot):
        self.do(["virsh", "-c", URI, "destroy", slot])

    def recreate_overlay(self, slot, image):
        """Fresh copy-on-write overlay on a library image at the configured size; the domain's cloud-init seed is untouched."""
        p, gib = self._overlay(slot), self.slots.get(slot, {}).get("size_gib")
        if gib and p.exists():
            have = json.loads(self.run(["qemu-img", "info", "-U", "--output=json", str(p)]) or "{}").get("virtual-size", 0)
            if have > gib * 2**30:
                raise RuntimeError(f"refusing to shrink {slot} from {have // 2**30} GiB to {gib} GiB")
        p.unlink(missing_ok=True)
        self.do(["qemu-img", "create", "-f", "qcow2", "-F", "qcow2", "-b", str(self._backing(image)), str(p),
                 *([f"{gib}G"] if gib else [])])

    def start(self, slot):
        self.do(["virsh", "-c", URI, "start", slot])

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
        # -U (force-share): a running guest holds a lock on its disk; without it this returns nothing and the
        # broker takes the slot for blank
        backing = json.loads(self.run(["qemu-img", "info", "-U", "--output=json", str(p)]) or "{}")
        b = backing.get("backing-filename")
        if not b:
            return None
        # the approved name for this backing file, else its file name
        return next((n for n in self.images or () if str(self._backing(n)) == b), os.path.basename(b))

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


def wait_ssh(slot, host, port, timeout, sleep=2.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if ssh_answers(host, port):
            return True
        time.sleep(sleep)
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
