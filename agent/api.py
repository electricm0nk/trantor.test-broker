"""lab-test-agent HTTP surface. Every call needs the bearer token; no request runs a command."""
import hmac
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml

from agent.guests import Guests, Virsh, wait_ssh
from agent.metrics import Stats, render
from agent.resets import Refused, Resets


def make_handler(guests: Guests, stats: Stats, token: str, resets: Resets):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, body, ctype="application/json"):
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _authed(self):
            got = self.headers.get("Authorization", "")
            return hmac.compare_digest(got.encode(), f"Bearer {token}".encode())

        def do_GET(self):
            if not self._authed():
                return self._send(401, '{"error": "unauthorized"}')
            if self.path == "/guests":
                return self._send(200, json.dumps(guests.list()))
            if self.path == "/metrics":
                return self._send(200, render(guests.names(), guests.host, stats), "text/plain; version=0.0.4")
            if self.path.startswith("/jobs/"):
                job = resets.get(self.path[len("/jobs/"):])
                if job:
                    return self._send(200, json.dumps(job))
            self._send(404, '{"error": "not found"}')

        def do_POST(self):
            if not self._authed():
                return self._send(401, '{"error": "unauthorized"}')
            parts = self.path.split("/")
            if len(parts) != 4 or parts[1] != "guests" or parts[3] != "reset":
                return self._send(404, '{"error": "not found"}')
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or "null")
                if not isinstance(body, dict) or "image" not in body or not (
                        body["image"] is None or isinstance(body["image"], str)):
                    raise ValueError
            except ValueError:
                return self._send(400, '{"error": "body must be {\\"image\\": <name>|null}"}')
            try:
                self._send(202, json.dumps({"job": resets.start(parts[2], body["image"])}))
            except Refused as r:
                self._send(r.code, json.dumps({"error": r.msg}))

        def log_message(self, *a):  # keep headers (the token) out of any log
            pass

    return Handler


def main(argv=None):
    """python -m agent.api <config.yml> (adds image_dir, images {name: backing path}, ssh_wait_s; a slot may set disk and size_gib); token read from the file named by LAB_TEST_AGENT_TOKEN_FILE."""
    cfg = yaml.safe_load(Path((argv or sys.argv)[1]).read_text())
    token = Path(os.environ["LAB_TEST_AGENT_TOKEN_FILE"]).read_text().strip()
    stats = Stats()
    host = Virsh(cfg["overlay_dir"], image_dir=cfg["image_dir"], images=cfg["images"],
                 slots={s["slot"]: s for s in cfg["slots"]})
    guests = Guests(host, cfg["slots"], cfg["deploy_lock"], stats)
    by_slot = {s["slot"]: s for s in cfg["slots"]}
    resets = Resets(host, by_slot, cfg["images"], cfg["deploy_lock"], stats,
                    lambda slot: wait_ssh(slot, by_slot[slot]["ssh_host"], by_slot[slot]["ssh_port"],
                                          cfg.get("ssh_wait_s", 180)))
    ThreadingHTTPServer((cfg.get("listen", "0.0.0.0"), cfg.get("port", 8443)),
                        make_handler(guests, stats, token, resets)).serve_forever()


if __name__ == "__main__":
    main()
