"""Broker HTTP API: POST /lease, PUT|DELETE /lease/<id>, POST /lease/<id>/extend, GET /status, GET /metrics."""
import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from broker.leases import HEARTBEAT_S, TTL_S, Gone, Refused
from broker.metrics import Metrics

log = logging.getLogger("broker.api")
MAX_WAIT_S = 300


def make_server(leases, auth, machines, addr=("0.0.0.0", 8080), router=None, monitor=None, lock=None):
    """machines: {name: {"host", "ssh_port", "user"?}}; it is the ssh answer for a granted machine when no router
    is given. With a router, machines come from the providers; `lock` is shared with the timer loop (re-entrant)."""
    metrics, lock = Metrics(leases.s), lock or threading.RLock()

    class H(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):  # method and path only; headers (the token) are never logged
            log.info("%s %s", self.command, self.path.split("?")[0])

        def reply(self, code, body, ctype="application/json"):
            data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def body(self):
            n = int(self.headers.get("Content-Length") or 0)
            try:
                return json.loads(self.rfile.read(n) or b"{}")
            except ValueError:
                return None

        def handle_any(self):
            project = auth.project(self.headers.get("Authorization"))
            if project is None:
                return self.reply(401, {"error": "unauthorized"})
            req = self.body()
            if not isinstance(req, dict):
                return self.reply(400, {"error": "bad json"})
            parts = self.path.split("?")[0].strip("/").split("/")
            try:
                with lock:
                    code, out = self.route(project, parts, req)
            except Gone:
                code, out = 410, {"error": "lease ended"}
            except Refused as e:
                code, out = (404 if "unknown lease" in str(e) else 409), {"error": str(e)}
            if isinstance(out, str):
                return self.reply(code, out, "text/plain; version=0.0.4")
            self.reply(code, out)

        def route(self, project, parts, req):
            m = self.command
            if m == "GET" and parts == ["status"]:
                return 200, self.status()
            if m == "GET" and parts == ["metrics"]:
                return 200, metrics.render()
            if m == "POST" and parts == ["lease"]:
                return self.lease(project, req)
            if len(parts) >= 2 and parts[0] == "lease":
                row = leases.s.one("SELECT project, machine FROM leases WHERE id=?", parts[1])
                if row is not None and row["project"] != project:
                    return 403, {"error": "not your lease"}
                if m == "PUT" and len(parts) == 2:
                    return 200, leases.heartbeat(parts[1], req.get("output_at"))
                if m == "DELETE" and len(parts) == 2:
                    leases.release(parts[1])
                    if monitor is not None and req.get("sync_failed"):
                        monitor.report_sync_failed(row["machine"])
                    return 200, {}
                if m == "POST" and parts[2:] == ["extend"]:
                    return 200, leases.extend(parts[1])
            return 404, {"error": "not found"}

        def lease(self, project, req):
            allowed = auth.allowed_pools(project)
            asked = req.get("pools") or allowed
            if req.get("project", project) != project or any(p not in allowed for p in asked):
                return 403, {"error": "pool not allowed for this project"}
            leases.sweep()
            if router is not None:
                m, starting = router.pick(asked, req.get("prefer", "fast"), min(req.get("wait") or 0, MAX_WAIT_S))
                if m is None:
                    metrics.refuse(project)
                    return 409, {"reason": "starting" if starting else "no free machine", "starting": starting}
                lid = leases.grant(m.name, req.get("kind", "other"), req.get("holder"), project)
                return 200, {"lease": lid, "machine": m.name, "tier": m.tier,
                             "ssh": {"host": m.host, "port": m.ssh_port, "user": "vm-runner"},
                             "heartbeat": HEARTBEAT_S, "ttl": TTL_S, "cap": leases.s.one("SELECT cap FROM leases WHERE id=?", lid)["cap"]}
            free = leases.s.one("SELECT name, tier FROM machines WHERE state='free' ORDER BY tier, name")
            if free is None:
                metrics.refuse(project)
                return 409, {"reason": "no free machine", "starting": False}
            lid = leases.grant(free["name"], req.get("kind", "other"), req.get("holder"), project)
            ssh = {"host": machines[free["name"]]["host"], "port": machines[free["name"]]["ssh_port"],
                   "user": machines[free["name"]].get("user", "vm-runner")}
            return 200, {"lease": lid, "machine": free["name"], "tier": free["tier"], "ssh": ssh,
                         "heartbeat": HEARTBEAT_S, "ttl": TTL_S,
                         "cap": leases.s.one("SELECT cap FROM leases WHERE id=?", lid)["cap"]}

        def status(self):
            leases.sweep()
            now = leases.clock()
            rows = leases.s.all(
                "SELECT m.name, m.tier, m.state, l.holder, l.project, l.kind, l.started, l.cap FROM machines m"
                " LEFT JOIN leases l ON l.machine=m.name AND l.ended IS NULL ORDER BY m.name")
            return {"machines": [{"name": r["name"], "tier": r["tier"], "state": r["state"], "holder": r["holder"],
                                  "project": r["project"], "kind": r["kind"], "cap": r["cap"],
                                  "lease_age": None if r["started"] is None else now - r["started"]} for r in rows],
                    "elastic_in_use": leases.s.one(
                        "SELECT COUNT(*) n FROM machines WHERE tier='elastic' AND state!='free'")["n"]}

        do_GET = do_POST = do_PUT = do_DELETE = handle_any

    return ThreadingHTTPServer(addr, H)
