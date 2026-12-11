"""A fake Proxmox API served over real HTTP: cluster resources, clone, config, firewall, start/stop, delete, tasks."""
import json
import re
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class FakePVE:
    def __init__(self, token="test-broker@pve!broker=sekret", templates=("codex",), vcpu=4, gib=16):
        self.token, self.calls, self.fail_start, self.ignore = token, [], False, ()   # ignore: settings the fake silently drops
        self.vms = {100: {"vmid": 100, "node": "pve1", "name": "service-vm", "pool": "svc", "status": "running", "maxcpu": 8,
                              "maxmem": 8 * 2**30, "template": 0}}
        for i, n in enumerate(templates):
            self.vms[200 + i] = {"vmid": 200 + i, "node": "pve1", "name": n, "pool": "templates", "status": "stopped",
                                     "maxcpu": vcpu, "maxmem": gib * 2**30, "template": 1,
                                     "cfg": {"net0": "virtio=BC:24:11:00:00:01,bridge=vmbr0"}}
        self.fw, self.fwopt = {}, {}
        pve = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def go(self):
                if self.headers.get("Authorization") != f"PVEAPIToken={pve.token}":
                    return self.out(401, None)
                n = int(self.headers.get("Content-Length") or 0)
                form = dict(urllib.parse.parse_qsl(self.rfile.read(n).decode())) if n else {}
                pve.calls.append((self.command, self.path, form))
                code, data = pve.route(self.command, self.path.split("?")[0], form)
                self.out(code, data)

            def out(self, code, data):
                body = json.dumps({"data": data}).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            do_GET = do_POST = do_PUT = do_DELETE = go

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.srv.server_port}"

    def add_clone(self, vmid, name, status="running"):
        self.vms[vmid] = {"vmid": vmid, "node": "pve1", "name": name, "pool": "test", "status": status, "maxcpu": 4,
                              "maxmem": 16 * 2**30, "template": 0}

    def clones(self):
        return [v for v in self.vms.values() if v["pool"] == "test"]

    def route(self, method, path, form):
        if path == "/cluster/resources":
            return 200, [dict(v) for v in self.vms.values()]
        if m := re.fullmatch(r"/nodes/\w+/tasks/(.+)/status", path):
            return 200, {"status": "stopped", "exitstatus": "FAILED" if "bad" in m[1] else "OK"}
        if m := re.fullmatch(r"/nodes/\w+/qemu/(\d+)/clone", path):
            src = self.vms[int(m[1])]
            self.vms[int(form["newid"])] = dict(src, vmid=int(form["newid"]), name=form["name"], pool=form["pool"],
                                                status="stopped", template=0, full=form["full"],
                                    cfg=dict(src.get("cfg", {})))
            return 200, "UPID:ok"
        if m := re.fullmatch(r"/nodes/\w+/qemu/(\d+)/(config|firewall/options|firewall/rules|status/start|status/stop)", path):
            vm = self.vms[int(m[1])]
            if m[2] == "status/start":
                if self.fail_start:
                    return 200, "UPID:bad"
                vm["status"] = "running"
                return 200, "UPID:ok"
            if m[2] == "status/stop":
                vm["status"] = "stopped"
                return 200, "UPID:ok"
            if method == "GET":
                return 200, {"config": vm["cfg"], "firewall/options": self.fwopt.get(vm["vmid"], {}),
                             "firewall/rules": self.fw.get(vm["vmid"], [])}[m[2]]
            if m[2] == "config":
                vm["cfg"].update({k: v for k, v in form.items() if k not in self.ignore})
            elif m[2] == "firewall/options":
                self.fwopt.setdefault(vm["vmid"], {}).update({k: v for k, v in form.items() if k not in self.ignore})
            elif m[2] == "firewall/rules" and "rule" not in self.ignore:
                self.fw.setdefault(vm["vmid"], []).append(form)
            return 200, None
        if m := re.fullmatch(r"/nodes/\w+/qemu/(\d+)/agent/network-get-interfaces", path):
            return 200, {"result": [{"name": "lo", "ip-addresses": [{"ip-address": "127.0.0.1", "ip-address-type": "ipv4"}]},
                                    {"name": "eth0", "ip-addresses": [{"ip-address": f"10.9.0.{int(m[1]) % 200}",
                                                                       "ip-address-type": "ipv4"}]}]}
        if method == "DELETE" and (m := re.fullmatch(r"/nodes/\w+/qemu/(\d+)", path)):
            del self.vms[int(m[1])]
            return 200, "UPID:ok"
        return 404, None
