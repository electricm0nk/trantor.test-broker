#!/usr/bin/env bash
# Owner step for STC-01 (E6.1): turn the Proxmox datacenter firewall on so per-VM firewalls (and the
# `test-fence` group) take effect, without losing access to the host.
#
#   ops/owner/proxmox-datacenter-firewall.sh            # DRY RUN: prints what it would do, changes nothing
#   APPLY=1 ops/owner/proxmox-datacenter-firewall.sh    # applies
#
# Env: PVE_SSH (root@10.0.0.48), LAN (10.0.0.0/24, the network allowed to the host), EXTRA_SRC
# (optional extra source CIDR allowed to the host, e.g. the tailnet 100.64.0.0/10 if you reach Proxmox that way).
#
# What it does, in order (a failure stops the script before the firewall is turned on):
#  1. adds datacenter rules ACCEPT in from $LAN: tcp 22 (SSH), 8006 (web/API), 5900:5999 and 3128 (consoles), ping;
#  2. validates the compiled ruleset (pve-firewall compile);
#  3. arms a watchdog ON THE HOST that switches the datacenter firewall off again after 180 s;
#  4. turns the firewall on with policy_in DROP, policy_out ACCEPT (nothing on the host talks out less than today);
#  5. checks SSH and 8006 from here still work; only then disarms the watchdog. If you are locked out the
#     watchdog turns the firewall off by itself within 3 minutes.
# Existing VMs are unaffected: a VM's own firewall is off until `enable=1` is set on it (net0 needs firewall=1 too).
# Single node `trantor`, no corosync peers, so no cluster-traffic rule is needed; add one if a node joins.
# Rollback any time:  ssh root@10.0.0.48 pvesh set /cluster/firewall/options --enable 0
set -Eeuo pipefail
PVE_SSH=${PVE_SSH:-root@10.0.0.48}
LAN=${LAN:-10.0.0.0/24}
EXTRA_SRC=${EXTRA_SRC:-}
APPLY=${APPLY:-0}
HOST=${PVE_SSH#*@}
# One SSH connection for the whole run: the password (if any) is asked once, then reused.
CM="${XDG_RUNTIME_DIR:-/tmp}/tb-pve-%r@%h:%p"
SSH_OPTS=(-o ConnectTimeout=10 -o ControlMaster=auto -o "ControlPath=$CM" -o ControlPersist=300)
pve() { ssh "${SSH_OPTS[@]}" "$PVE_SSH" "$@"; }
trap 'ssh "${SSH_OPTS[@]}" -O exit "$PVE_SSH" 2>/dev/null || true' EXIT
run() { if [[ $APPLY == 1 ]]; then pve "$@"; else printf 'DRY: ssh %s %s\n' "$PVE_SSH" "$*"; fi; }

pve true || { echo "cannot ssh to $PVE_SSH" >&2; exit 1; }
echo "datacenter firewall now: $(pve pvesh get /cluster/firewall/options --output-format json)"
echo "host rules now: $(pve pvesh get /cluster/firewall/rules --output-format json)"

pos=0
rule() { # rule <comment> <args...>; skipped when a rule with that comment exists
  local c=$1; shift
  if pve pvesh get /cluster/firewall/rules --output-format json | grep -qF "\"comment\":\"$c\""; then
    echo "rule '$c': exists"; return
  fi
  run pvesh create /cluster/firewall/rules --enable 1 --type in --action ACCEPT --pos "$pos" --comment "'$c'" "$@"
}
for src in $LAN $EXTRA_SRC; do
  rule "tb-fw ssh from $src"      --source "$src" --proto tcp --dport 22;         pos=$((pos+1))
  rule "tb-fw web/api from $src"  --source "$src" --proto tcp --dport 8006;       pos=$((pos+1))
  rule "tb-fw console from $src"  --source "$src" --proto tcp --dport 5900:5999;  pos=$((pos+1))
  rule "tb-fw spice from $src"    --source "$src" --proto tcp --dport 3128;       pos=$((pos+1))
  rule "tb-fw ping from $src"     --source "$src" --proto icmp;                   pos=$((pos+1))
done

if [[ $APPLY != 1 ]]; then
  echo "DRY: pve-firewall compile (validate), arm 180 s watchdog, pvesh set /cluster/firewall/options --enable 1 --policy_in DROP --policy_out ACCEPT, check ssh+8006, disarm"
  echo "Dry run only. Re-run with APPLY=1 to apply."; exit 0
fi

pve pve-firewall compile >/dev/null || { echo "ruleset does not compile; firewall left off" >&2; exit 1; }
pve 'rm -f /run/tb-fw-ok; nohup sh -c "sleep 180; [ -e /run/tb-fw-ok ] || pvesh set /cluster/firewall/options --enable 0" >/dev/null 2>&1 &'
pve pvesh set /cluster/firewall/options --enable 1 --policy_in DROP --policy_out ACCEPT
sleep 5
# The shared SSH connection was opened before the firewall went on, so it proves nothing: open NEW connections.
if timeout 10 bash -c "exec 3<>/dev/tcp/$HOST/22 && head -c 4 <&3 | grep -q SSH" && curl -ksS -m 10 -o /dev/null "https://$HOST:8006/"; then
  pve touch /run/tb-fw-ok
  echo "OK: firewall enabled, SSH and 8006 reachable from here, watchdog disarmed."
  echo "datacenter firewall now: $(pve pvesh get /cluster/firewall/options --output-format json)"
else
  echo "host unreachable after enabling; the watchdog turns the firewall off within 3 minutes" >&2; exit 1
fi
