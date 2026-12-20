#!/usr/bin/env python3
"""lab-lease: run a command on a leased test machine, or locally when the broker does not answer.

    lab-lease run --image <pool> [--kind <kind>] -- <command...>
    lab-lease status

Environment: LAB_LEASE_URL (broker), LAB_LEASE_TOKEN (this project's bearer token),
LAB_LEASE_SSH (ssh program, default "ssh"), LAB_LEASE_HEARTBEAT (seconds; default: the broker's answer).
The committed tree (HEAD) is sent as a git bundle; uncommitted changes are not. Standard library only.
"""
import argparse
import json
import os
import shlex
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

TIMEOUT_S = 5


def call(method, path, body=None):
    req = urllib.request.Request(
        os.environ["LAB_LEASE_URL"].rstrip("/") + path, method=method, data=json.dumps(body or {}).encode(),
        headers={"Authorization": "Bearer " + os.environ.get("LAB_LEASE_TOKEN", "")})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, {}


def heartbeats(lid, every, stop):
    while not stop.wait(every):
        try:
            if call("PUT", "/lease/" + lid)[0] == 410:  # lease gone: nothing left to keep alive
                return
        except OSError:
            pass  # a missed beat is covered by the broker's 90 s TTL


def run_remote(lease, cmd):
    """Send HEAD as a bundle over ssh, clone it on the machine, run cmd there; return its exit code."""
    ssh = lease["ssh"]
    # shortcut: host keys are not checked, test machines are reset and re-keyed; pin them if that changes
    argv = shlex.split(os.environ.get("LAB_LEASE_SSH", "ssh")) + [
        "-p", str(ssh["port"]), "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=no",
        "-o", "UserKnownHostsFile=/dev/null", f"{ssh['user']}@{ssh['host']}",
        # non-login shell: load what a login shell loads, the images put their toolchain on PATH there
        'for f in /etc/profile "$HOME/.profile"; do if [ -f "$f" ]; then . "$f"; fi; done; '
        'd=$(mktemp -d) && cat > "$d/t.bundle" && git clone -q "$d/t.bundle" "$d/w" && cd "$d/w" && '
        + shlex.join(cmd)]
    bundle = subprocess.Popen(["git", "bundle", "create", "-q", "-", "HEAD"], stdout=subprocess.PIPE)
    rc = subprocess.run(argv, check=False, stdin=bundle.stdout).returncode
    bundle.stdout.close()
    if bundle.wait() != 0:
        print("lab-lease: git bundle failed", file=sys.stderr)
        return 1
    return rc


def run(image, kind, cmd):
    try:
        code, lease = call("POST", "/lease", {"pools": [image], "kind": kind, "holder": os.uname().nodename})
    except OSError as e:
        code, lease = 0, {"error": str(e)}
    if code != 200:
        print(f"lab-lease: no machine (broker answer {code or 'none'}); running locally", file=sys.stderr)
        return subprocess.run(cmd, check=False).returncode
    stop, t0 = threading.Event(), time.time()
    every = float(os.environ.get("LAB_LEASE_HEARTBEAT") or lease["heartbeat"])
    threading.Thread(target=heartbeats, args=(lease["lease"], every, stop), daemon=True).start()
    rc = 1
    try:
        rc = run_remote(lease, cmd)
    finally:
        stop.set()
        try:
            call("DELETE", "/lease/" + lease["lease"], {"exit": rc, "seconds": round(time.time() - t0)})
        except OSError:
            pass  # the heartbeat stops, so the broker reclaims the machine within its TTL
    return rc


def status():
    code, out = call("GET", "/status")
    if code != 200:
        print(f"lab-lease: broker answered {code}", file=sys.stderr)
        return 1
    for m in out["machines"]:
        print(f"{m['name']:<12} {m['tier']:<8} {m['state']:<10} {m['project'] or '-':<10} {m['kind'] or '-':<8}"
              f" {m['holder'] or '-'} {'' if m['lease_age'] is None else str(int(m['lease_age'])) + 's'}")
    print(f"elastic in use: {out['elastic_in_use']}")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="lab-lease")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--image", required=True)
    r.add_argument("--kind", default="other")
    r.add_argument("command", nargs=argparse.REMAINDER)
    sub.add_parser("status")
    a = p.parse_args(argv)
    if a.cmd == "status":
        try:
            return status()
        except OSError as e:
            print(f"lab-lease: broker unreachable: {e}", file=sys.stderr)
            return 1
    cmd = a.command[1:] if a.command[:1] == ["--"] else a.command
    if not cmd:
        p.error("no command given")
    return run(a.image, a.kind, cmd)


if __name__ == "__main__":
    sys.exit(main())
