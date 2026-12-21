#!/usr/bin/env bash
# Last step before power-off, as root: remove what must not ship in an image.
set -Eeuo pipefail
rm -rf /opt/src /tmp/* /var/tmp/* /root/.cache /home/*/.cache/pip
rm -f /etc/ssh/ssh_host_* /root/.ssh/authorized_keys /home/ubuntu/.ssh/authorized_keys /home/*/.bash_history /root/.bash_history
rm -f /home/*/.git-credentials /home/*/.netrc /home/*/.docker/config.json
rm -rf /var/lib/fwupd/pki   # a per-machine private key that fwupd makes again on demand
apt-get -o DPkg::Lock::Timeout=300 clean
cloud-init clean --logs --seed
# Network that fits any machine. The build VM's netplan names the build VM's network card (MAC). A machine that boots
# this image with no cloud-init data keeps cloud-init off, so that file would stay and the machine would have no
# address (first live smoke run, 2026-12-21).
rm -f /etc/netplan/50-cloud-init.yaml
printf 'network:\n  version: 2\n  ethernets:\n    lan:\n      match: {name: "e*"}\n      dhcp4: true\n' >/etc/netplan/01-test-image.yaml
chmod 600 /etc/netplan/01-test-image.yaml
echo 'network: {config: disabled}' >/etc/cloud/cloud.cfg.d/99-test-image-network.cfg
truncate -s 0 /etc/machine-id
fstrim -a || true
sync
