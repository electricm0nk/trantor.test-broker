"""Counters and peaks the agent keeps, and the Prometheus text rendering."""
import threading


class Stats:
    def __init__(self):
        self._lock = threading.Lock()
        self.resetting: set[str] = set()
        self.resets: dict[str, int] = {}
        self.reset_seconds: dict[str, float] = {}
        self.mem_peak: dict[str, float] = {}
        self.disk_peak: dict[str, float] = {}

    def reset_started(self, slot):
        with self._lock:
            self.resetting.add(slot)

    def reset_finished(self, slot, seconds):
        with self._lock:
            self.resetting.discard(slot)
            self.resets[slot] = self.resets.get(slot, 0) + 1
            self.reset_seconds[slot] = self.reset_seconds.get(slot, 0.0) + seconds

    def reset_running(self, slot):
        with self._lock:
            return slot in self.resetting

    def observe(self, slot, mem_gib, disk_gib):
        with self._lock:
            self.mem_peak[slot] = max(self.mem_peak.get(slot, 0.0), mem_gib)
            self.disk_peak[slot] = max(self.disk_peak.get(slot, 0.0), disk_gib)


def render(slots, host, stats) -> str:
    out = []

    def metric(name, help_, kind, rows):
        out.append(f"# HELP {name} {help_}")
        out.append(f"# TYPE {name} {kind}")
        out.extend(f"{name}{lbl} {val:g}" for lbl, val in rows)

    lab = lambda s: f'{{slot="{s}"}}'
    for s in slots:
        stats.observe(s, host.memory_gib(s), host.overlay_used_gb(s))
    metric("lab_test_agent_guest_running", "1 when the guest is running", "gauge",
           [(lab(s), host.running(s)) for s in slots])
    metric("lab_test_agent_resets_total", "Completed resets", "counter",
           [(lab(s), stats.resets.get(s, 0)) for s in slots])
    metric("lab_test_agent_reset_seconds_total", "Seconds spent in completed resets", "counter",
           [(lab(s), stats.reset_seconds.get(s, 0.0)) for s in slots])
    metric("lab_test_agent_host_cpu_busy_ratio", "Host CPU busy, all users, 0 to 1", "gauge",
           [("", host.host_cpu_busy())])
    metric("lab_test_agent_guest_memory_peak_gib", "Peak guest memory since agent start", "gauge",
           [(lab(s), stats.mem_peak[s]) for s in slots])
    metric("lab_test_agent_guest_disk_peak_gib", "Peak guest overlay size since agent start", "gauge",
           [(lab(s), stats.disk_peak[s]) for s in slots])
    return "\n".join(out) + "\n"
