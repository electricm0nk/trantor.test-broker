import fcntl
import json
import time

import pytest


def post(call, server, slot, body, **kw):
    code, text = call(server, f"/guests/{slot}/reset", method="POST", body=body if isinstance(body, bytes) else json.dumps(body).encode(), **kw)
    return code, json.loads(text)


def job(call, server, jid, want="running"):
    """Poll until the job leaves `want`."""
    for _ in range(200):
        code, text = call(server, f"/jobs/{jid}")
        assert code == 200
        j = json.loads(text)
        if j["state"] != want:
            return j
        time.sleep(0.01)
    raise AssertionError("job did not finish")


def test_reset_recreates_overlay_boots_and_reports_done(call, server, host):
    code, body = post(call, server, "test-01", {"image": "codex-a.qcow2"})
    assert code == 202
    j = job(call, server, body["job"])
    assert j["state"] == "done" and j["seconds"] >= 0 and "error" not in j
    assert host.calls == [("power_off", "test-01"), ("recreate_overlay", "test-01", "codex-a.qcow2"),
                          ("start", "test-01")]
    g = {x["slot"]: x for x in json.loads(call(server, "/guests")[1])}
    assert g["test-01"]["image"] == "codex-a.qcow2" and not g["test-01"]["reset_running"]


def test_reset_of_a_stopped_guest_skips_power_off(call, server, host):
    _, body = post(call, server, "test-02", {"image": "codex-b.qcow2"})
    assert job(call, server, body["job"])["state"] == "done"
    assert [c[0] for c in host.calls] == ["recreate_overlay", "start"]


def test_reset_counted_in_metrics(call, server):
    job(call, server, post(call, server, "test-01", {"image": "codex-a.qcow2"})[1]["job"])
    assert 'lab_test_agent_resets_total{slot="test-01"} 1' in call(server, "/metrics")[1].splitlines()


def test_blank_slot_powers_off_and_keeps_the_overlay(call, server, host):
    code, body = post(call, server, "test-01", {"image": None})
    assert code == 202
    assert job(call, server, body["job"])["state"] == "done"
    assert host.calls == [("power_off", "test-01")]
    assert host.up["test-01"] is False


def test_blank_slot_already_off_is_done(call, server, host):
    assert job(call, server, post(call, server, "test-02", {"image": None})[1]["job"])["state"] == "done"
    assert host.calls == []


def test_unapproved_image_is_400_and_changes_nothing(call, server, host):
    for image in ["../../etc/passwd", "codex-c.qcow2", ""]:
        assert post(call, server, "test-01", {"image": image})[0] == 400
    assert host.calls == []


@pytest.mark.parametrize("body", [b"", b"not json", b"[]", b"{}", b'{"image": 3}'])
def test_malformed_body_is_400(call, server, body):
    assert post(call, server, "test-01", body)[0] == 400


def test_unknown_slot_is_404(call, server):
    assert post(call, server, "test-09", {"image": None})[0] == 404


def test_reset_without_token_is_401(call, server, host):
    assert post(call, server, "test-01", {"image": None}, token=None)[0] == 401
    assert host.calls == []


def test_deploy_lock_held_is_409_and_nothing_runs(call, server, host, lock_path):
    lock_path.touch()
    with open(lock_path) as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        code, body = post(call, server, "test-01", {"image": "codex-a.qcow2"})
    assert code == 409 and "deploy lock" in body["error"]
    assert host.calls == []
    assert post(call, server, "test-01", {"image": None})[0] == 202  # lock released: accepted


def test_reset_running_is_409_for_that_slot_only(call, server, host):
    host.gate.clear()
    first = post(call, server, "test-01", {"image": "codex-a.qcow2"})
    assert first[0] == 202
    code, body = post(call, server, "test-01", {"image": "codex-b.qcow2"})
    assert code == 409 and "already running" in body["error"]
    other = post(call, server, "test-02", {"image": None})
    assert other[0] == 202
    host.gate.set()
    assert job(call, server, first[1]["job"])["state"] == "done"
    assert post(call, server, "test-01", {"image": None})[0] == 202


def test_job_reports_running_then_done(call, server, host):
    host.gate.clear()
    jid = post(call, server, "test-02", {"image": "codex-a.qcow2"})[1]["job"]
    assert json.loads(call(server, f"/jobs/{jid}")[1])["state"] == "running"
    host.gate.set()
    assert job(call, server, jid)["state"] == "done"


def test_failed_step_marks_job_failed_and_frees_the_slot(call, server, host):
    host.fail_on = "start"
    j = job(call, server, post(call, server, "test-01", {"image": "codex-a.qcow2"})[1]["job"])
    assert j["state"] == "failed" and "start failed" in j["error"]
    host.fail_on = None
    assert post(call, server, "test-01", {"image": None})[0] == 202


def test_ssh_not_answering_fails_the_job(call, server, _ssh_answers):
    _ssh_answers["v"] = False
    j = job(call, server, post(call, server, "test-01", {"image": "codex-a.qcow2"})[1]["job"])
    assert j["state"] == "failed" and "ssh" in j["error"]


def test_unknown_job_is_404(call, server):
    assert call(server, "/jobs/nope")[0] == 404

