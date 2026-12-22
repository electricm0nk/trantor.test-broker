"""The `proxmox` provider: elastic VMs, linked-cloned from a pool template into Proxmox pool `test` behind `test-fence`."""
import json
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

from broker.health import banner_ok, evaluate, ssh_probe
from broker.providers import Health, Machine, Provider

FENCE_GROUP = "test-fence"
CPUUNITS = 100          # service VMs run at the Proxmox default of 1024; clones yield to them
NAMESERVERS = "1.1.1.1 9.9.9.9"   # public: LAN DNS sits inside 10/8, which the fence drops
VMID_FIRST = 9100       # clone ids start here. The broker's token sees only pool `test`, so the block must be free by
                        # agreement: 9000/9001 are other VMs, 9700 the base template, 9800-9899 the builder, 9990 the fence proof.
MAC_PREFIX = "02:54:42:00:00"   # clone 9100 is ...:11, 9101 is ...:12, and so on; the builder uses ...:01 and ...:02
TASK_TIMEOUT_S = 300


class BudgetExceeded(RuntimeError):
    """A new VM would pass max_vms, max_gib or max_vcpu from pools.yml."""


class FenceUnconfirmed(RuntimeError):
    """A clone's fence settings did not read back as set; the clone is destroyed and the lease refused."""


class PveApi:
    """Proxmox REST with an API token. The secret is only ever put in the Authorization header."""

    def __init__(self, api_url, token_id, token_secret, timeout=30, verify_tls=True, cafile=None):
        self.url, self.timeout = api_url.rstrip("/"), timeout
        self._auth = f"PVEAPIToken={token_id}={token_secret}"
        # cafile: the cluster's own root CA; Proxmox signs its API certificate itself, so no public CA knows it
        self._ctx = ssl.create_default_context(cafile=cafile) if verify_tls else ssl._create_unverified_context()
        if verify_tls and cafile:   # that CA has no keyUsage extension, which Python 3.13+ refuses by default
            self._ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT

    def call(self, method, path, data=None):
        body = None if data is None else urllib.parse.urlencode(data).encode()
        req = urllib.request.Request(self.url + path, method=method, data=body, headers={"Authorization": self._auth})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout, context=self._ctx) as r:
                return json.loads(r.read())["data"]
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"proxmox {method} {path} -> {e.code}") from None


class ProxmoxProvider(Provider):
    def __init__(self, api, pools, budget, pool="test", clock=time.monotonic, sleep=time.sleep,
                 probe=ssh_probe, banner=banner_ok, task_timeout=TASK_TIMEOUT_S):
        """api: PveApi-like (.call). pools: config/pools.yml `pools`. budget: its `elastic_budget`.
        The template of pool X is the Proxmox template VM named X (default-and-flag, no template id in config)."""
        self.api, self.pools, self.budget, self.pve_pool = api, pools, budget, pool
        self.clock, self.sleep, self.probe, self.banner, self.task_timeout = clock, sleep, probe, banner, task_timeout
        self.idle_since: dict[str, float] = {}

    def _vms(self):
        """The broker's own clones in Proxmox pool `test`: named tb-<pool>-<id>. The image builder's VMs (tb-build,
        tb-smoke) share the pool; the start sweep destroyed a running build VM twice (2026-12-21)."""
        return [v for v in self.api.call("GET", "/cluster/resources?type=vm")
                if v.get("pool") == self.pve_pool and not v.get("template")
                and v.get("name", "").startswith(tuple(f"tb-{p}-" for p in self.pools))]

    def _template(self, pool):
        for v in self.api.call("GET", "/cluster/resources?type=vm"):
            if v.get("template") and v.get("name") == self.pools[pool]["image"]:
                return v
        raise RuntimeError(f"no template named {self.pools[pool]['image']}")

    def _wait(self, node, upid):
        end = self.clock() + self.task_timeout
        while True:
            st = self.api.call("GET", f"/nodes/{node}/tasks/{upid}/status")
            if st["status"] == "stopped":
                if st.get("exitstatus") != "OK":
                    raise RuntimeError(f"proxmox task failed: {st.get('exitstatus')}")
                return
            if self.clock() > end:
                raise RuntimeError("proxmox task timed out")
            self.sleep(1)

    def _ip(self, v):
        try:
            res = self.api.call("GET", f"/nodes/{v['node']}/qemu/{v['vmid']}/agent/network-get-interfaces")["result"]
        except RuntimeError:   # guest agent not up yet
            return ""
        for nic in res:
            for a in nic.get("ip-addresses", []):
                if a["ip-address-type"] == "ipv4" and not a["ip-address"].startswith("127."):
                    return a["ip-address"]
        return ""

    def _machine(self, v):
        pool = v["name"].split("-")[1] if v["name"].startswith("tb-") else None
        return Machine(v["name"], "elastic", pool, self._ip(v) if v["status"] == "running" else "", 22, str(v["vmid"]),
                       self.pools.get(pool, {}).get("guest_user", "ubuntu"))

    def machines(self):
        return [self._machine(v) for v in self._vms()]

    def create(self, pool):
        """Clone, fence, start. Raises BudgetExceeded before anything is cloned."""
        tpl, vms = self._template(pool), self._vms()
        b = self.budget
        if (len(vms) + 1 > b["max_vms"] or sum(v["maxmem"] for v in vms) + tpl["maxmem"] > b["max_gib"] * 2**30
                or sum(v["maxcpu"] for v in vms) + tpl["maxcpu"] > b["max_vcpu"]):
            raise BudgetExceeded(f"elastic budget {b} would be passed")
        node = tpl["node"]
        # Lowest free id, so ids and MACs repeat: the LAN's DHCP pool is small and the owner reserves one address per
        # MAC. A new MAC for every clone used the pool up (2026-12-21).
        vmid = min(set(range(VMID_FIRST, VMID_FIRST + len(vms) + 1)) - {v["vmid"] for v in vms})
        mac = f"{MAC_PREFIX}:{0x11 + vmid - VMID_FIRST:02x}"
        name = f"tb-{pool}-{vmid}"
        self._wait(node, self.api.call("POST", f"/nodes/{node}/qemu/{tpl['vmid']}/clone",
                                       {"newid": vmid, "name": name, "pool": self.pve_pool, "full": 0}))
        try:
            base = f"/nodes/{node}/qemu/{vmid}"
            model, *rest = [p for p in self.api.call("GET", f"{base}/config")["net0"].split(",") if not p.startswith("firewall=")]
            net0 = ",".join([f"{model.split('=')[0]}={mac}", *rest, "firewall=1"])
            self.api.call("PUT", f"{base}/config", {"cpuunits": CPUUNITS, "net0": net0, "nameserver": NAMESERVERS,
                                                    "ipconfig0": "ip=dhcp"})
            self.api.call("PUT", f"{base}/firewall/options", {"enable": 1, "dhcp": 1})
            self.api.call("POST", f"{base}/firewall/rules", {"type": "group", "action": FENCE_GROUP, "enable": 1})
            self._confirm_fence(base)
            self._wait(node, self.api.call("POST", f"{base}/status/start"))
        except Exception:
            self._drop({"node": node, "vmid": vmid})   # never leave an unfenced clone behind
            raise
        self.idle_since[name] = self.clock()
        return Machine(name, "elastic", pool, "", 22, str(vmid), self.pools[pool].get("guest_user", "ubuntu"))

    def _confirm_fence(self, base):
        """Read the settings back; the fence counts only when Proxmox reports it."""
        cfg, opt = self.api.call("GET", f"{base}/config"), self.api.call("GET", f"{base}/firewall/options")
        rules = self.api.call("GET", f"{base}/firewall/rules")
        ok = ("firewall=1" in cfg.get("net0", "").split(",") and cfg.get("nameserver") == NAMESERVERS and cfg.get("ipconfig0") == "ip=dhcp"
              and int(cfg.get("cpuunits", 0)) == CPUUNITS and str(opt.get("enable")) == "1" and str(opt.get("dhcp")) == "1"
              and any(r.get("type") == "group" and r.get("action") == FENCE_GROUP and str(r.get("enable")) == "1"
                      for r in rules))
        if not ok:
            raise FenceUnconfirmed(f"fence settings of {base} did not read back")

    def _drop(self, v):
        base = f"/nodes/{v['node']}/qemu/{v['vmid']}"
        try:
            self._wait(v["node"], self.api.call("POST", f"{base}/status/stop"))
        except RuntimeError:
            pass   # already stopped
        self._wait(v["node"], self.api.call("DELETE", f"{base}?purge=1"))

    def destroy(self, m):
        v = next((v for v in self._vms() if str(v["vmid"]) == m.slot), None)
        if v is not None:
            self._drop(v)
        self.idle_since.pop(m.name, None)

    def health(self, m):
        v = next((v for v in self._vms() if str(v["vmid"]) == m.slot), None)
        if v is None or v["status"] != "running":
            return Health(False, ("running",))
        host = self._ip(v)
        if not host or not self.banner(host, m.ssh_port):
            return Health(False, ("banner",))
        return evaluate(True, self.probe(Machine(m.name, m.tier, m.pool, host, m.ssh_port, m.slot, m.user),
                                         self.pools[m.pool]["marker"]))

    def sweep(self, leased):
        """On broker start: destroy every VM in pool `test` that holds no lease. Returns the names destroyed."""
        gone = [v["name"] for v in self._vms() if v["name"] not in leased]
        for v in [v for v in self._vms() if v["name"] in gone]:
            self._drop(v)
        return gone

    def reap_idle(self, leased):
        """Destroy unleased VMs idle for the pool's idle_min, keeping min_warm per pool. Returns names destroyed."""
        now, gone, warm = self.clock(), [], {}
        vms = [self._machine_name(v) for v in self._vms()]
        for name, pool in vms:
            if name in leased:
                self.idle_since.pop(name, None)
            else:
                self.idle_since.setdefault(name, now)
                warm.setdefault(pool, []).append(name)
        for pool, names in warm.items():
            names.sort(key=lambda n: self.idle_since[n])   # longest idle goes first
            spare = len(names) - self.pools[pool]["min_warm"]
            for n in names[:max(spare, 0)]:
                if now - self.idle_since[n] >= self.pools[pool]["idle_min"] * 60:
                    v = next(v for v in self._vms() if v["name"] == n)
                    self._drop(v)
                    self.idle_since.pop(n)
                    gone.append(n)
        return gone

    @staticmethod
    def _machine_name(v):
        return v["name"], v["name"].split("-")[1]
