"""Refuse to publish an image that carries keys, tokens or .env files (the bucket is public-read on the LAN)."""
import fnmatch
import os
import re
from pathlib import Path

NAME_RULES = [".env", ".env.*", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519", "*.p12", "*.pfx", ".netrc",
              ".git-credentials", ".vault-token", "ssh_host_*_key"]
NAME_OK = [".env.example", ".env.sample", ".env.template", "Windows_TemporaryKey.pfx"]   # the .pfx is a stock CMake template
# A private key is its marker AND a key body (optional `Name: value` header lines first). The marker alone is in every
# SSH and TLS program (ssh, sshd, libgnutls: first live build, 2026-12-20). The AWS id must stand alone: binary tables
# hold longer runs of capitals.
CONTENT_RE = re.compile(
    rb"-----BEGIN [A-Z ]*PRIVATE" rb" KEY-----[\r\n]+(?:[A-Za-z0-9-]+: [^\r\n]*[\r\n]+)*[\r\n]*[A-Za-z0-9+/]{40,}|h[v]s\.[A-Za-z0-9_-]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|github_[p]at_[A-Za-z0-9_]{20,}"
    rb"|(?<![A-Za-z0-9])AKIA[0-9A-Z]{16}(?![A-Za-z0-9])|xox[baprs]-[A-Za-z0-9-]{10,}|Bearer[ ][A-Za-z0-9._-]{20,}|_authToken=[^\s$]")
# Not scanned for content: pseudo filesystems and vendor trees whose test fixtures hold sample keys. Names are still checked.
SKIP_CONTENT = ["proc/*", "sys/*", "dev/*", "run/*", "usr/share/*", "usr/lib/python3*", "var/lib/dpkg/*", "etc/ssl/certs/*",
                "usr/lib/x86_64-linux-gnu/libgnutls.so.*",   # the library carries a public self-test key
                "*/.cargo/registry/*", "*/node_modules/*", "*/.rustup/*", "*/.pub-cache/*", "*/go/pkg/mod/*"]
MAX_BYTES = 2 << 20


def scan_tree(root: Path, allow: list[str] = ()) -> list[str]:
    """Findings as `<path>: <rule>`, never the matched text. `allow` globs (from images.yml scan_allow) are relative to root."""
    root, found = Path(root), []
    for dp, dns, fns in os.walk(root):
        rel_dir = os.path.relpath(dp, root)
        dns[:] = [d for d in dns if not os.path.islink(os.path.join(dp, d))]
        for fn in fns:
            p = os.path.join(dp, fn)
            rel = os.path.normpath(os.path.join(rel_dir, fn))
            if os.path.islink(p) or any(fnmatch.fnmatch(rel, g) for g in allow):
                continue
            if fn not in NAME_OK and any(fnmatch.fnmatch(fn, g) for g in NAME_RULES):
                found.append(f"/{rel}: secret file name")
                continue
            if any(fnmatch.fnmatch(rel, g) for g in SKIP_CONTENT):
                continue
            try:
                if os.path.getsize(p) > MAX_BYTES:
                    continue
                with open(p, "rb") as f:
                    m = CONTENT_RE.search(f.read())
            except OSError:
                continue
            if m:
                found.append(f"/{rel}: secret pattern {m.group(0)[:6].decode('ascii', 'replace')}...")
    return sorted(found)
