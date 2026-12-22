"""The real pieces behind builder.build: a Proxmox build VM driven over SSH to the Proxmox host, git checkouts, the bucket.

Not exercised by tests/ (they use fakes); first live run is the owner-gated build after the fence proof.
Runs on Hermes: the `test-fence` group lets only Hermes SSH into a build VM. Needs on Hermes: ssh, scp, git, tar,
libguestfs-tools (guestmount), aws CLI. Env (names only, values come from Vault through Semaphore):
  PVE_SSH            ssh target on the Proxmox host that may run qm, pvesm, qemu-img   (default root@10.0.0.48)
  BUILD_TEMPLATE     name of the Proxmox template made from the Ubuntu 24.04 cloud image (builder/README.md)
  BUILD_SSH_KEY      private key file on Hermes whose public half is in the template and in TB_AUTHORIZED_KEYS
  BUILD_STORAGE      Proxmox storage for smoke-run disks
  GH_TOKEN           read access to the project repos (never written to an image or a log)
  VM_IMAGES_ENDPOINT, VM_IMAGES_BUCKET (default vm-images), AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY
"""
import base64
import contextlib
import json
import os
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

NAMESERVERS = "1.1.1.1 9.9.9.9"      # public: LAN DNS sits inside 10/8, which the fence drops
ID_RANGE = range(9800, 9900)         # clear of broker clones (9100+), the base template (9700) and the fence proof (9990)
MAC_BUILD, MAC_SMOKE = "02:54:42:00:00:01", "02:54:42:00:00:02"   # fixed, so the small DHCP pool of the LAN is not used up
SSH_OPTS = ["-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10"]


def sh(argv, **kw):
    return subprocess.run(argv, check=True, capture_output=True, text=True, **kw).stdout


class LiveBackend:
    def __init__(self, env=os.environ, sleep=time.sleep):
        self.pve = env.get("PVE_SSH", "root@10.0.0.48")
        self.template, self.key, self.storage = env["BUILD_TEMPLATE"], env["BUILD_SSH_KEY"], env.get("BUILD_STORAGE", "local-lvm")
        self.sleep = sleep

    def host(self, cmd: str) -> str:
        return sh(["ssh", *SSH_OPTS, self.pve, cmd])

    def _fence(self, vmid: int, mac: str) -> None:
        """Same settings the broker applies to clones (broker/providers/proxmox.py), read back before the VM starts."""
        net = next(ln for ln in self.host(f"qm config {vmid}").splitlines() if ln.startswith("net0:"))[6:].split(",firewall=")[0]
        model, rest = net.split(",", 1)
        net = f"{model.split('=')[0]}={mac},{rest}"   # a fixed MAC: the owner reserves its DHCP address
        self.host(f"qm set {vmid} --cpuunits 100 --nameserver '{NAMESERVERS}' --ipconfig0 ip=dhcp --net0 '{net},firewall=1'")
        self.host(f"pvesh set /nodes/$(hostname)/qemu/{vmid}/firewall/options --enable 1 --dhcp 1")
        self.host(f"pvesh create /nodes/$(hostname)/qemu/{vmid}/firewall/rules --type group --action test-fence --enable 1")
        cfg = self.host(f"qm config {vmid}")
        opts = json.loads(self.host(f"pvesh get /nodes/$(hostname)/qemu/{vmid}/firewall/options --output-format json"))
        rules = json.loads(self.host(f"pvesh get /nodes/$(hostname)/qemu/{vmid}/firewall/rules --output-format json"))
        ok = ("firewall=1" in cfg and "cpuunits: 100" in cfg and str(opts.get("enable")) == "1"
              and any(r.get("action") == "test-fence" for r in rules))
        if not ok:
            raise RuntimeError(f"fence on VM {vmid} did not read back; VM left stopped for the caller to destroy")

    def _new_id(self) -> int:
        used = {v["vmid"] for v in json.loads(self.host("pvesh get /cluster/resources --type vm --output-format json"))}
        return next(i for i in ID_RANGE if i not in used)

    def _ip(self, vmid: int) -> str:
        for _ in range(60):
            try:
                for nic in json.loads(self.host(f"qm guest cmd {vmid} network-get-interfaces")):
                    for a in nic.get("ip-addresses", []):
                        if a["ip-address-type"] == "ipv4" and not a["ip-address"].startswith("127."):
                            return a["ip-address"]
            except (subprocess.CalledProcessError, ValueError):
                pass
            self.sleep(5)
        raise RuntimeError(f"VM {vmid} reported no address in 5 min")

    def _ssh(self, ip, user, cmd):
        return subprocess.run(["ssh", *SSH_OPTS, "-i", self.key, f"{user}@{ip}", cmd], capture_output=True, text=True, check=False)

    def _wait_ssh(self, ip, user):
        for _ in range(60):
            if self._ssh(ip, user, "true").returncode == 0:
                return
            self.sleep(5)
        raise RuntimeError(f"ssh to {user}@{ip} never answered")

    def _create(self, clone_args: str) -> tuple[int, str]:
        vmid = self._new_id()
        try:
            self.host(clone_args.format(id=vmid))
            self._fence(vmid, MAC_BUILD)
            self.host(f"qm start {vmid}")
            return vmid, self._ip(vmid)
        except BaseException:
            self.destroy(vmid)
            raise

    def boot(self):
        vmid, ip = self._create(f"qm clone $(qm list | awk '$2==\"{self.template}\"{{{{print $1}}}}') {{id}} --name tb-build "
                                f"--pool test --full 0")
        self._wait_ssh(ip, "ubuntu")
        return (vmid, ip)

    def put(self, vm, local: Path, remote: str) -> None:
        sh(["scp", *SSH_OPTS, "-i", self.key, "-r", str(local), f"ubuntu@{vm[1]}:/tmp/.put"])
        self._ssh(vm[1], "ubuntu", f"sudo rm -rf {shlex.quote(remote)} && sudo mkdir -p $(dirname {shlex.quote(remote)}) "
                                   f"&& sudo mv /tmp/.put {shlex.quote(remote)}").check_returncode()

    def run(self, vm, argv, env) -> int:
        cmd = " ".join(["env"] + [f"{k}={shlex.quote(v)}" for k, v in env.items()] + [shlex.quote(a) for a in argv])
        return subprocess.run(["ssh", *SSH_OPTS, "-i", self.key, f"ubuntu@{vm[1]}", cmd], check=False).returncode

    def export(self, vm, dest: Path) -> None:
        vmid = vm[0]
        self.host(f"qm shutdown {vmid} --timeout 180 || qm stop {vmid}")
        disk = self.host(f"qm config {vmid}").split("scsi0: ")[1].split(",")[0]
        remote = f"/var/tmp/tb-build-{vmid}.qcow2"
        try:
            self.host(f"qemu-img convert -O qcow2 -c \"$(pvesm path {disk})\" {remote}")
            sh(["scp", *SSH_OPTS, f"{self.pve}:{remote}", str(dest)])
        finally:
            self.host(f"rm -f {remote}")

    def destroy(self, vm) -> None:
        vmid = vm if isinstance(vm, int) else vm[0]
        self.host(f"qm stop {vmid} --skiplock 1 >/dev/null 2>&1; qm destroy {vmid} --purge 1 >/dev/null 2>&1 || true")

    @contextlib.contextmanager
    def mounted(self, image: Path):
        with tempfile.TemporaryDirectory() as mp:
            sh(["guestmount", "--ro", "-a", str(image), "-i", mp])
            try:
                yield Path(mp)
            finally:
                subprocess.run(["guestunmount", mp], check=False)

    def smoke(self, image: Path, marker: str) -> bool:
        vmid, remote = self._new_id(), f"/var/tmp/tb-smoke-{image.name}"
        sh(["scp", *SSH_OPTS, str(image), f"{self.pve}:{remote}"])
        try:
            self.host(f"qm create {vmid} --name tb-smoke --pool test --memory 8192 --cores 4 --agent 1 --ostype l26 "
                      # the image boots only from the controller type it was built on (the template's); default is LSI
                      f"--scsihw virtio-scsi-pci "
                      f"--net0 virtio,bridge=vmbr0,firewall=1 --scsi0 {self.storage}:0,import-from={remote} --boot order=scsi0")
            self._fence(vmid, MAC_SMOKE)
            self.host(f"qm start {vmid}")
            ip = self._ip(vmid)
            self._wait_ssh(ip, "tester")
            return self._ssh(ip, "tester", f"bash -lc {shlex.quote(marker)}").returncode == 0
        finally:
            self.destroy(vmid)
            self.host(f"rm -f {remote}")


def fetch_repo(repo: str, branch: str, commit: str | None, env=os.environ) -> tuple[str, Path]:
    """Checkout exactly one commit (given, or the branch head) into a fresh dir without .git. The token travels in the
    environment of the git process, not its arguments."""
    work = Path(tempfile.mkdtemp(prefix="tb-src-"))
    cred = base64.b64encode(f"x-access-token:{env['GH_TOKEN']}".encode()).decode()
    genv = {**env, "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.extraheader",
            "GIT_CONFIG_VALUE_0": f"Authorization: Basic {cred}"}
    git = ["git", "-C", str(work / "repo")]
    sh(["git", "init", "-q", str(work / "repo")])
    sh([*git, "fetch", "-q", "--depth", "1", f"https://github.com/{repo}.git", commit or branch], env=genv)
    sha = sh([*git, "rev-parse", "FETCH_HEAD"]).strip()
    tree = work / "tree"
    tree.mkdir()
    subprocess.run(f"git -C {shlex.quote(str(work / 'repo'))} archive FETCH_HEAD | tar -x -C {shlex.quote(str(tree))}",
                   shell=True, check=True)
    return sha, tree


def publish_s3(path: Path, key: str, env=os.environ) -> None:
    bucket = env.get("VM_IMAGES_BUCKET", "vm-images")
    cmd = ["aws", "s3", "cp", "--only-show-errors", "--endpoint-url", env["VM_IMAGES_ENDPOINT"], str(path), f"s3://{bucket}/{key}"]
    for left in (2, 1, 0):   # one failed upload threw away a 75-minute build, with no error text (2026-12-22)
        r = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if r.returncode == 0:
            return
        print(f"upload failed, {left} tries left: {r.stderr.strip()[-600:]}", file=sys.stderr, flush=True)
        if left:
            time.sleep(60)
    r.check_returncode()
