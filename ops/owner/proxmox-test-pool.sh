#!/usr/bin/env bash
# Owner step for STC-01 (E6.1): Proxmox pool `test`, a broker user and API token limited to it,
# and the `test-fence` firewall security group. Stores the token in Vault. Prints no secret.
#
# Run from a machine where you can `ssh root@<proxmox>` and where `vault` is logged in with
# write access to the `hermes` mount (your own login, not the Hermes AppRole):
#
#   ops/owner/proxmox-test-pool.sh                      # defaults below
#   PVE_SSH=root@10.0.0.48 PVE_STORAGE=local-lvm ops/owner/proxmox-test-pool.sh
#
# Safe to re-run: existing pool, role, user, ACLs and group are left as they are, and an existing
# token is not replaced. Pass ROTATE=1 to replace the token (the old one is deleted).
#
# It does NOT turn the Proxmox firewall on. The `test-fence` group does nothing until the
# datacenter firewall is enabled and the group is attached to a VM. The script reports whether the
# datacenter firewall is on; turning it on is a separate decision because it also changes what
# reaches the host itself.
set -Eeuo pipefail

PVE_SSH=${PVE_SSH:-root@10.0.0.48}
PVE_STORAGE=${PVE_STORAGE:-local-lvm}     # storage for linked clones and templates
PVE_BRIDGE=${PVE_BRIDGE:-vmbr0}
POOL=test
ROLE=TestBroker
PVE_USER=test-broker@pve
TOKEN_NAME=broker
VAULT_PATH=test-broker/proxmox            # in the `hermes` mount
ROTATE=${ROTATE:-0}

# Rights on pool `test` only: clone, configure, power and destroy test VMs. No Sys.* and no rights
# outside the pool, storage and bridge below.
PRIVS="VM.Allocate VM.Clone VM.Audit VM.PowerMgmt VM.Config.CDROM VM.Config.CPU VM.Config.Cloudinit \
VM.Config.Disk VM.Config.HWType VM.Config.Memory VM.Config.Network VM.Config.Options \
Datastore.AllocateSpace Datastore.Audit Pool.Audit SDN.Use"

say() { printf '%s\n' "$*"; }
die() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }

command -v vault >/dev/null || die "vault CLI not found"
vault token lookup >/dev/null 2>&1 || die "vault is not logged in (set VAULT_ADDR and log in first)"
# One SSH connection for the whole run: the password (if any) is asked once, then reused.
CM="${XDG_RUNTIME_DIR:-/tmp}/tb-pve-%r@%h:%p"
SSH_OPTS=(-o ConnectTimeout=10 -o ControlMaster=auto -o "ControlPath=$CM" -o ControlPersist=300)
trap 'ssh "${SSH_OPTS[@]}" -O exit "$PVE_SSH" 2>/dev/null || true' EXIT
say "connecting to $PVE_SSH (set PVE_SSH to the same user@host you use by hand, e.g. PVE_SSH=root@trantor)"
ssh "${SSH_OPTS[@]}" "$PVE_SSH" true || die "cannot ssh to $PVE_SSH"

# ssh hands the remote side one command line, so quote every argument for it.
pve() { ssh "${SSH_OPTS[@]}" "$PVE_SSH" "$(printf '%q ' "$@")"; }

say "== Proxmox $(pve pveversion | head -1)"

pve pvesm status --storage "$PVE_STORAGE" >/dev/null 2>&1 || die "storage $PVE_STORAGE not found"

# Pool
if pve pveum pool list --output-format json | grep -q "\"poolid\":\"$POOL\""; then
  say "pool $POOL: exists"
else
  pve pveum pool add "$POOL" --comment "STC-01 test machine broker: disposable test VMs" && say "pool $POOL: created"
fi

# Role
if pve pveum role list --output-format json | grep -q "\"roleid\":\"$ROLE\""; then
  pve pveum role modify "$ROLE" --privs "$PRIVS" && say "role $ROLE: privileges set"
else
  pve pveum role add "$ROLE" --privs "$PRIVS" && say "role $ROLE: created"
fi

# User (no password: API token only)
if pve pveum user list --output-format json | grep -q "\"userid\":\"$PVE_USER\""; then
  say "user $PVE_USER: exists"
else
  pve pveum user add "$PVE_USER" --comment "STC-01 broker (trantor.test-broker); token only" && say "user $PVE_USER: created"
fi

# ACLs: the pool, the clone storage, the bridge. The token (privsep 0) has exactly these rights.
acl() { pve pveum acl modify "$1" --roles "$ROLE" "${@:2}"; }
acl "/pool/$POOL" --users "$PVE_USER"
acl "/storage/$PVE_STORAGE" --users "$PVE_USER"
acl "/sdn/zones/localnetwork/$PVE_BRIDGE" --users "$PVE_USER"
say "acl: $ROLE on /pool/$POOL, /storage/$PVE_STORAGE, /sdn/zones/localnetwork/$PVE_BRIDGE for $PVE_USER"

# Token (privilege-separated off, so it has exactly the user's rights above)
have_token=0
pve pveum user token list "$PVE_USER" --output-format json | grep -q "\"tokenid\":\"$TOKEN_NAME\"" && have_token=1
if [[ $have_token == 1 && $ROTATE != 1 ]]; then
  say "token $PVE_USER!$TOKEN_NAME: exists, not replaced (ROTATE=1 to replace)"
  vault kv get -mount=hermes -field=token_id "$VAULT_PATH" >/dev/null 2>&1 \
    && say "vault hermes/$VAULT_PATH: present" \
    || say "WARNING: vault hermes/$VAULT_PATH missing; re-run with ROTATE=1 to make a new token and store it"
else
  [[ $have_token == 1 ]] && pve pveum user token remove "$PVE_USER" "$TOKEN_NAME" && say "old token removed"
  json=$(pve pveum user token add "$PVE_USER" "$TOKEN_NAME" --privsep 0 \
          --comment "STC-01 broker; Vault hermes/$VAULT_PATH" --output-format json)
  secret=$(printf '%s' "$json" | python3 -c 'import json,sys; print(json.load(sys.stdin)["value"])')
  unset json
  printf '%s' "$secret" | vault kv put -mount=hermes "$VAULT_PATH" \
      token_id="$PVE_USER!$TOKEN_NAME" api_url="https://${PVE_SSH#*@}:8006/api2/json" \
      pool="$POOL" storage="$PVE_STORAGE" bridge="$PVE_BRIDGE" token_secret=- >/dev/null
  unset secret
  say "token $PVE_USER!$TOKEN_NAME: created; stored in vault hermes/$VAULT_PATH (fields: token_id, token_secret, api_url, pool, storage, bridge)"
fi

# Fence security group: inert until the datacenter firewall is on and the group is attached.
if pve pvesh get /cluster/firewall/groups --output-format json | grep -q '"group":"test-fence"'; then
  say "firewall group test-fence: exists (rules left as they are)"
else
  pve pvesh create /cluster/firewall/groups --group test-fence \
      --comment "STC-01: test VMs reach the internet only, never the LAN, tailnet or link-local"
  # Rules are evaluated top-down. Proxmox puts every new rule at the TOP and ignores --pos on create (seen live
  # 2026-12-20: the group came out in reverse, so nothing outbound was blocked). So create them bottom-up.
  add() { pve pvesh create /cluster/firewall/groups/test-fence --enable 1 "$@" >/dev/null; }
  add --type out --action ACCEPT --comment "everything else outbound (internet)"
  add --type out --action DROP --dest 169.254.0.0/16 --comment "no link-local"
  add --type out --action DROP --dest 100.64.0.0/10 --comment "no tailnet"
  add --type out --action DROP --dest 192.168.0.0/16 --comment "no RFC 1918"
  add --type out --action DROP --dest 172.16.0.0/12 --comment "no RFC 1918"
  add --type out --action DROP --dest 10.0.0.0/8 --comment "no LAN (10/8); DNS must be public, set by cloud-init"
  add --type in --action DROP --comment "nothing else inbound"
  add --type in --action ACCEPT --source 10.0.0.134 --proto tcp --dport 22 --comment "SSH from Hermes"
  order=$(pve pvesh get /cluster/firewall/groups/test-fence --output-format json | python3 -c 'import json,sys; r=sorted(json.load(sys.stdin), key=lambda x: x["pos"]); print(r[0]["type"], r[0]["action"], r[-1]["type"], r[-1]["action"])')
  [[ $order == "in ACCEPT out ACCEPT" ]] || die "test-fence rules are in the wrong order ($order); fix them before any VM uses the group"
  say "firewall group test-fence: created (8 rules)"
fi

# Report only; change nothing.
dc=$(pve pvesh get /cluster/firewall/options --output-format json)
say "datacenter firewall: $(printf '%s' "$dc" | python3 -c 'import json,sys; d=json.load(sys.stdin); print("ENABLED" if d.get("enable") else "disabled", "| policy_in:", d.get("policy_in","ACCEPT"), "| policy_out:", d.get("policy_out","ACCEPT"))')"
say "pve-firewall service: $(pve pve-firewall status 2>&1 | head -1)"
say ""
say "Done. Nothing here started, stopped or changed an existing VM, and the firewall state above is unchanged."
