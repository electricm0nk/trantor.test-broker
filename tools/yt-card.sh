#!/usr/bin/env bash
# Run tools/yt_card.py on Hermes with the Hermes AppRole. Never uses the local Vault session.
#   tools/yt-card.sh state TB-19 "In Progress"
set -Eeuo pipefail
HERMES=${HERMES:-ubuntu@hermes}
here=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
ssh -o BatchMode=yes "$HERMES" 'mkdir -p /tmp/tb-yt && chmod 700 /tmp/tb-yt'
scp -q "$here/yt_card.py" "$HERMES:/tmp/tb-yt/yt_card.py"
args=$(printf '%q ' "$@")
ssh -o BatchMode=yes "$HERMES" "set -a && . ~/.hermes/vault-approle.env && set +a && \
  export VAULT_TOKEN=\$(vault write -field=token auth/approle/login role_id=\"\$VAULT_ROLE_ID\" secret_id=\"\$VAULT_SECRET_ID\") && \
  python3 -I /tmp/tb-yt/yt_card.py $args"
