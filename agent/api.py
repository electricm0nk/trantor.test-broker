"""lab-test-agent HTTP surface. Every call needs the bearer token; no request runs a command."""
import hmac
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import yaml

from agent.guests import Guests, Virsh
from agent.metrics import Stats, render


def make_handler(guests: Guests, stats: Stats, token: str):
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
            self._send(404, '{"error": "not found"}')

        def log_message(self, *a):  # keep headers (the token) out of any log
            pass

    return Handler


def main(argv=None):
    """python -m agent.api <config.yml>; token read from the file named by LAB_TEST_AGENT_TOKEN_FILE."""
    cfg = yaml.safe_load(Path((argv or sys.argv)[1]).read_text())
    token = Path(os.environ["LAB_TEST_AGENT_TOKEN_FILE"]).read_text().strip()
    stats = Stats()
    guests = Guests(Virsh(cfg["overlay_dir"]), cfg["slots"], cfg["deploy_lock"], stats)
    ThreadingHTTPServer((cfg.get("listen", "0.0.0.0"), cfg.get("port", 8443)),
                        make_handler(guests, stats, token)).serve_forever()


if __name__ == "__main__":
    main()
