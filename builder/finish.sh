#!/usr/bin/env bash
# Last step before power-off, as root: remove what must not ship in an image.
set -Eeuo pipefail
rm -rf /opt/src /tmp/* /var/tmp/* /root/.cache /home/*/.cache/pip
rm -f /etc/ssh/ssh_host_* /root/.ssh/authorized_keys /home/ubuntu/.ssh/authorized_keys /home/*/.bash_history /root/.bash_history
rm -f /home/*/.git-credentials /home/*/.netrc /home/*/.docker/config.json
rm -rf /var/lib/fwupd/pki   # a per-machine private key that fwupd makes again on demand
apt-get clean
cloud-init clean --logs --seed
truncate -s 0 /etc/machine-id
fstrim -a || true
sync
