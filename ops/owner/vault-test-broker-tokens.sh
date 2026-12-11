#!/usr/bin/env bash
# Owner step for STC-01: random bearer tokens the broker and its clients use, in Vault mount `hermes`.
# Prints field names only. Safe to re-run: an existing path is left as it is.
#
#   ops/owner/vault-test-broker-tokens.sh
#
# Needs `vault` logged in with write access to the `hermes` mount. The Hermes AppRole can already
# read and write hermes/test-broker/* (checked 2026-12-11), so agents read these without more grants.
set -Eeuo pipefail
command -v vault >/dev/null || { echo "vault CLI not found" >&2; exit 1; }
command -v openssl >/dev/null || { echo "openssl not found" >&2; exit 1; }
vault token lookup >/dev/null 2>&1 || { echo "vault is not logged in" >&2; exit 1; }

mk() {
  local path=$1; shift
  if vault kv get -mount=hermes "$path" >/dev/null 2>&1; then
    echo "hermes/$path: exists, left as is"; return
  fi
  local args=() f
  for f in "$@"; do args+=("$f=$(openssl rand -hex 32)"); done
  vault kv put -mount=hermes "$path" "${args[@]}" >/dev/null
  echo "hermes/$path: created (fields: $*)"
}

mk test-broker/agent token                          # broker -> lab-test-agent on terminus
mk test-broker/clients codex tripbinder fourdogs    # each project -> broker
vault kv list -mount=hermes test-broker
