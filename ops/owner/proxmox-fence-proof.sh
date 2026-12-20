#!/usr/bin/env bash
# Owner step for STC-01 (E6.1): prove the `test-fence` group from INSIDE a throwaway VM. Run after
# proxmox-datacenter-firewall.sh. Clones a template into pool `test`, fences it, probes from inside
# (through Hermes, the only host the fence lets SSH in), prints each probe's command and result, then
# destroys the clone. Exit 0 only when every probe behaves as required. Prints no secret.
#
#   TEMPLATE=<vmid> ops/owner/proxmox-fence-proof.sh
#
# Needs: a Linux template with the QEMU guest agent, cloud-init and an SSH key that Hermes's `ubuntu` user holds
# (SSH_USER, default ubuntu). The template's net0 must carry firewall=1 (the script sets it on the clone
# anyway). Env: PVE_SSH (root@10.0.0.48), NEWID (default 9990), HERMES (ubuntu@hermes), STORAGE n/a (linked clone).
set -Eeuo pipefail
PVE_SSH=${PVE_SSH:-root@10.0.0.48}; HERMES=${HERMES:-ubuntu@hermes}; SSH_USER=${SSH_USER:-ubuntu}
TEMPLATE=${TEMPLATE:?set TEMPLATE=<vmid of a template>}; NEWID=${NEWID:-9990}
# One SSH connection for the whole run: the password (if any) is asked once, then reused.
CM="${XDG_RUNTIME_DIR:-/tmp}/tb-pve-%r@%h:%p"
SSH_OPTS=(-o ConnectTimeout=10 -o ControlMaster=auto -o "ControlPath=$CM" -o ControlPersist=300)
pve() { ssh "${SSH_OPTS[@]}" "$PVE_SSH" "$@"; }
cleanup() { pve "qm stop $NEWID --skiplock 1 >/dev/null 2>&1; qm destroy $NEWID --purge 1 >/dev/null 2>&1" || true; }
trap cleanup EXIT

pve "qm clone $TEMPLATE $NEWID --name tb-fence-proof --pool test --full 0"
pve "qm set $NEWID --cpuunits 100 --nameserver 1.1.1.1 --ipconfig0 ip=dhcp"
net=$(pve "qm config $NEWID" | sed -n 's/^net0: //p'); net=${net%%,firewall=*}
pve "qm set $NEWID --net0 '${net},firewall=1'"
pve "pvesh set /nodes/\$(hostname)/qemu/$NEWID/firewall/options --enable 1 --dhcp 1"
pve "pvesh create /nodes/\$(hostname)/qemu/$NEWID/firewall/rules --type group --action test-fence --enable 1"
echo "cpuunits: $(pve "qm config $NEWID" | grep '^cpuunits')  (service VMs: default 1024)"
pve "qm start $NEWID"
for i in $(seq 40); do
  ip=$(pve "qm guest cmd $NEWID network-get-interfaces 2>/dev/null" | python3 -c '
import json,sys
try:
  for i in json.load(sys.stdin):
    for a in i.get("ip-addresses",[]):
      if a["ip-address-type"]=="ipv4" and not a["ip-address"].startswith("127."): print(a["ip-address"]); raise SystemExit
except Exception: pass') || true
  [[ -n ${ip:-} ]] && break; sleep 5
done
[[ -n ${ip:-} ]] || { echo "VM got no address"; exit 1; }
echo "clone address: $ip"

fail=0
probe() { # probe <expect ok|fail> <label> <command run inside the VM>
  local want=$1 label=$2 cmd=$3 rc=0
  ssh -o BatchMode=yes "$HERMES" "ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=15 $SSH_USER@$ip '$cmd'" >/dev/null 2>&1 || rc=$?
  if { [[ $want == ok && $rc == 0 ]] || [[ $want == fail && $rc != 0 && $rc != 255 ]]; }; then echo "PASS $label: $cmd -> exit $rc"
  else echo "FAIL $label: $cmd -> exit $rc (wanted $want)"; fail=1; fi
}
probe ok   "SSH from Hermes"  "true"
for t in 10.0.0.48:8006 10.0.0.8:22 172.16.0.1:22 192.168.1.1:80 100.64.0.1:22 169.254.169.254:80; do
  probe fail "blocked $t" "nc -zw3 ${t%:*} ${t#*:}"
done
probe ok "DNS"      "getent hosts github.com"
probe ok "internet" "curl -sI -m 10 https://github.com"
# SSH must come from Hermes only: from here (not Hermes) it must time out.
if timeout 8 nc -zw3 "$ip" 22 2>/dev/null; then echo "FAIL SSH from this machine reachable: nc -zw3 $ip 22"; fail=1; else echo "PASS SSH from a non-Hermes host refused: nc -zw3 $ip 22"; fi
exit $fail
