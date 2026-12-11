"""Test doubles: an in-memory provider, and a fake lab-test-agent served over real HTTP."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from broker.providers import Busy, Health, Machine, Provider


class FakeProvider(Provider):
    """slots: {name: pool|None}. health_ok: {name: bool}. Jobs finish when `finish()` is called."""

    def __init__(self, slots):
        self.pool = dict(slots)
        self.health_ok = {n: True for n in slots}
        self.resets, self.busy, self.running_jobs, self.n = [], False, set(), 0

    def machines(self):
        return [Machine(n, "fast", p, "10.0.0.8", 2222 + i, n) for i, (n, p) in enumerate(self.pool.items())]

    def health(self, m):
        ok = self.health_ok[m.name]
        return Health(ok, () if ok else ("disk",))

    def reset(self, m, image):
        if self.busy:
            raise Busy("deploy lock held")
        self.n += 1
        self.resets.append((m.name, image))
        self.pool[m.name] = image
        self.running_jobs.add(str(self.n))
        return str(self.n)

    def job(self, jid):
        return {"state": "running" if jid in self.running_jobs else "done", "seconds": 1}

    def finish(self):
        self.running_jobs.clear()


class FakeAgent:
    """Records calls; `guests` is what GET /guests returns; `busy` makes resets answer 409."""

    def __init__(self, token="agent-token"):
        self.token, self.calls, self.busy = token, [], False
        self.guests = [{"slot": "test-01", "running": True, "image": "codex"},
                       {"slot": "test-02", "running": False, "image": None}]
        agent = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def go(self):
                if self.headers.get("Authorization") != f"Bearer {agent.token}":
                    return self.out(401, {})
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n)) if n else None
                agent.calls.append((self.command, self.path, body))
                if self.command == "GET" and self.path == "/guests":
                    return self.out(200, agent.guests)
                if self.command == "GET" and self.path.startswith("/jobs/"):
                    return self.out(200, {"state": "done", "seconds": 1})
                if self.command == "POST" and self.path.endswith("/reset"):
                    return self.out(409 if agent.busy else 202, {"job": "j1"})
                self.out(404, {})

            def out(self, code, obj):
                data = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = go

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_port}"
