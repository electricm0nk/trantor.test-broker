import json
import logging
import threading
import urllib.error
import urllib.request

import pytest

from broker.api import make_server
from broker.auth import Auth
from broker.leases import Leases
from broker.store import Store
from tests.broker.test_leases import Clock

TOKENS = {"codex": "tok-codex-secret-1", "fourdogs": "tok-fourdogs-secret-2"}
POOLS = {"codex": {"projects": ["codex"]}, "fourdogs": {"projects": ["fourdogs"]}}
MACHINES = {"m1": {"host": "10.0.0.8", "ssh_port": 2222}}


def serve(path, clock):
    L = Leases(Store(path), clock)
    if not L.s.one("SELECT 1 FROM machines"):
        L.add_machine("m1")
    srv = make_server(L, Auth(TOKENS, POOLS), MACHINES, ("127.0.0.1", 0))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}"


def call(base, method, path, body=None, project="codex"):
    req = urllib.request.Request(base + path, method=method, data=json.dumps(body or {}).encode(),
                                 headers={"Authorization": f"Bearer {TOKENS[project]}"} if project else {})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


@pytest.fixture
def api(tmp_path):
    c = Clock()
    srv, base = serve(str(tmp_path / "b.db"), c)
    yield base, c, tmp_path
    srv.shutdown()


def test_api_lease_heartbeat_release_and_fencing(api):
    base, _, _ = api
    code, out = call(base, "POST", "/lease", {"pools": ["codex"], "kind": "cargo-test"})
    assert code == 200 and json.loads(out)["ssh"]["port"] == 2222
    lid = json.loads(out)["lease"]
    assert call(base, "PUT", f"/lease/{lid}")[0] == 200
    assert call(base, "POST", "/lease", {"kind": "cargo-test"})[0] == 409  # only machine is leased
    assert call(base, "DELETE", f"/lease/{lid}", {"exit": 0})[0] == 200
    assert call(base, "PUT", f"/lease/{lid}")[0] == 410
    assert call(base, "DELETE", f"/lease/{lid}")[0] == 410


def test_api_auth_rejects_missing_token_and_other_projects_pools(api):
    base, _, _ = api
    assert call(base, "GET", "/status", project=None)[0] == 401
    assert call(base, "POST", "/lease", {"pools": ["fourdogs"]})[0] == 403
    assert call(base, "POST", "/lease", {"pools": ["codex"]}, project="fourdogs")[0] == 403
    lid = json.loads(call(base, "POST", "/lease", {"pools": ["codex"]})[1])["lease"]
    assert call(base, "PUT", f"/lease/{lid}", project="fourdogs")[0] == 403


def test_api_status_and_metrics(api):
    base, _, _ = api
    call(base, "POST", "/lease", {"kind": "cargo-test", "holder": "h"})
    call(base, "POST", "/lease", {"kind": "cargo-test"})
    st = json.loads(call(base, "GET", "/status")[1])["machines"][0]
    assert st["state"] == "leased" and st["project"] == "codex" and st["holder"] == "h"
    text = call(base, "GET", "/metrics")[1]
    assert 'broker_grants_total{project="codex",tier="fast"} 1' in text
    assert 'broker_refusals_total{project="codex"} 1' in text


def test_api_restart_keeps_lease_and_client_can_reattach(api):
    base, c, tmp = api
    lid = json.loads(call(base, "POST", "/lease", {"kind": "cargo-test"})[1])["lease"]
    srv2, base2 = serve(str(tmp / "b.db"), c)  # a new process on the same database
    try:
        c.t += 30
        assert call(base2, "PUT", f"/lease/{lid}")[0] == 200
        assert json.loads(call(base2, "GET", "/status")[1])["machines"][0]["state"] == "leased"
    finally:
        srv2.shutdown()


def test_api_log_and_responses_never_contain_a_token(api, caplog):
    base, _, _ = api
    caplog.set_level(logging.DEBUG)
    bodies = [call(base, "POST", "/lease", {"kind": "x"})[1], call(base, "GET", "/status")[1],
              call(base, "GET", "/metrics")[1], call(base, "POST", "/lease", {"pools": ["fourdogs"]})[1]]
    req = urllib.request.Request(base + "/status", headers={"Authorization": "Bearer wrong-token-value"})
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(req)
    assert caplog.text and "broker.api" in caplog.text
    for secret in [*TOKENS.values(), "wrong-token-value"]:
        assert secret not in caplog.text and not any(secret in b for b in bodies)


def test_api_lease_ssh_user_is_ubuntu_unless_the_machine_configures_one(api):
    base, _, _ = api
    assert json.loads(call(base, "POST", "/lease", {"pools": ["codex"]})[1])["ssh"]["user"] == "ubuntu"
    MACHINES["m1"]["user"] = "tester"
    try:
        L = Leases(Store(":memory:"), Clock())
        L.add_machine("m1")
        srv = make_server(L, Auth(TOKENS, POOLS), MACHINES, ("127.0.0.1", 0))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        out = call(f"http://127.0.0.1:{srv.server_port}", "POST", "/lease", {"pools": ["codex"]})[1]
        srv.shutdown()
    finally:
        del MACHINES["m1"]["user"]
    assert json.loads(out)["ssh"]["user"] == "tester"
