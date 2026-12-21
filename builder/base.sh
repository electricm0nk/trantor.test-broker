#!/usr/bin/env bash
# Shared base script: run as root in the build VM (Ubuntu 24.04 cloud image) before any project script.
# Users, SSH, Docker, git and build tools. Nothing secret is written here; TB_AUTHORIZED_KEYS holds PUBLIC keys only.
set -Eeuo pipefail
export DEBIAN_FRONTEND=noninteractive
: "${TB_AUTHORIZED_KEYS:?public keys the broker and Hermes use to reach test machines}"
case $TB_AUTHORIZED_KEYS in *PRIVATE*) echo "refusing: a private key was passed as an authorized key" >&2; exit 1;; esac

# First boot: cloud-init and the apt timers hold the apt lock (first live build failed on it). Wait for them, and
# switch the timers off: a test machine must not start its own package runs in the middle of a lease.
cloud-init status --wait >/dev/null 2>&1 || true
systemctl disable --now apt-daily.timer apt-daily-upgrade.timer unattended-upgrades.service >/dev/null 2>&1 || true
while pgrep -x apt-get >/dev/null || pgrep -x dpkg >/dev/null || pgrep -f unattended-upgr >/dev/null; do sleep 3; done
apt-get -o DPkg::Lock::Timeout=300 update
apt-get -o DPkg::Lock::Timeout=300 install -y --no-install-recommends ca-certificates curl wget git git-lfs build-essential pkg-config cmake \
  libssl-dev jq unzip zip xz-utils zstd rsync openssh-server docker.io docker-compose-v2 python3 python3-venv python3-pip \
  qemu-guest-agent cloud-init xvfb sudo
systemctl enable ssh docker qemu-guest-agent

id tester >/dev/null 2>&1 || useradd -m -s /bin/bash -G docker,sudo tester
echo 'tester ALL=(ALL) NOPASSWD:ALL' >/etc/sudoers.d/90-tester && chmod 0440 /etc/sudoers.d/90-tester
install -d -m 700 -o tester -g tester /home/tester/.ssh
printf '%s\n' "$TB_AUTHORIZED_KEYS" >/home/tester/.ssh/authorized_keys
chown tester:tester /home/tester/.ssh/authorized_keys && chmod 600 /home/tester/.ssh/authorized_keys
install -d -m 755 -o tester -g tester /opt/warm
cat >/etc/ssh/sshd_config.d/90-test-image.conf <<'CONF'
PasswordAuthentication no
PermitRootLogin no
CONF
# Public DNS only: behind the Proxmox fence the resolver that DHCP hands out (the LAN router) is blocked, and
# `qm set --nameserver` has no effect on a DHCP interface (seen in the fence proof, 2026-12-20).
install -d /etc/systemd/resolved.conf.d
printf '[Resolve]\nDNS=1.1.1.1 9.9.9.9\nDomains=~.\n' >/etc/systemd/resolved.conf.d/10-public-dns.conf
# Overlay boots (terminus) have no cloud-init datasource, so sshd makes its own host keys: finish.sh deletes the build's.
install -d /etc/systemd/system/ssh.service.d
# The unit's own `sshd -t` fails with no host keys, and a drop-in line is added after it: reset the list so the keys
# are made first (the first image that booted had no sshd, 2026-12-21).
printf '[Service]\nExecStartPre=\nExecStartPre=/usr/bin/ssh-keygen -A\nExecStartPre=/usr/sbin/sshd -t\n' >/etc/systemd/system/ssh.service.d/hostkeys.conf
