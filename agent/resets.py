"""Guest resets as background jobs. A reset runs one fixed sequence on one slot; nothing a caller sends is executed."""
import threading
import time
import uuid

from agent.guests import lock_held


class Refused(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code, self.msg = code, msg


class Resets:
    def __init__(self, host, slots, approved, lock_path, stats, wait_ssh, clock=time.monotonic):
        self.host, self.slots, self.approved = host, set(slots), set(approved)
        self.lock_path, self.stats, self.wait_ssh, self.clock = lock_path, stats, wait_ssh, clock
        self._mu = threading.Lock()
        # shortcut: jobs are kept in memory for the agent's life, a few per reset; prune if the agent runs for months.
        self.jobs: dict[str, dict] = {}

    def start(self, slot, image):
        """Validate, claim the slot and start the job. Raises Refused(404|400|409)."""
        if slot not in self.slots:
            raise Refused(404, "unknown slot")
        if image is not None and image not in self.approved:
            raise Refused(400, "image is not on the approved list")
        with self._mu:
            if lock_held(self.lock_path):
                raise Refused(409, "deploy lock held")
            if self.stats.reset_running(slot):
                raise Refused(409, "reset already running")
            self.stats.reset_started(slot)
            jid = uuid.uuid4().hex
            job = self.jobs[jid] = {"state": "running", "slot": slot, "t0": self.clock()}
        threading.Thread(target=self._run, args=(job, slot, image), daemon=True).start()
        return jid

    def _run(self, job, slot, image):
        err = None
        try:
            if self.host.running(slot):
                self.host.power_off(slot)
            if image is not None:
                self.host.recreate_overlay(slot, image)
                self.host.start(slot)
                if not self.wait_ssh(slot):
                    raise RuntimeError("ssh did not answer in time")
        except Exception as e:  # noqa: BLE001  the job reports the failure; the agent keeps serving
            err = str(e) or type(e).__name__
        secs = round(self.clock() - job["t0"], 1)
        self.stats.reset_finished(slot, secs)
        job.update(seconds=secs, state="failed" if err else "done", **({"error": err} if err else {}))

    def get(self, jid):
        job = self.jobs.get(jid)
        if job is None:
            return None
        out = {"state": job["state"], "seconds": job.get("seconds", round(self.clock() - job["t0"], 1))}
        if "error" in job:
            out["error"] = job["error"]
        return out
