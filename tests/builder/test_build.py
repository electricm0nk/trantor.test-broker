import pytest

from builder import build, images
from tests.builder.fakes import FakeBackend, make_tree, write_images

SHA = "a" * 40
PEM = "-----BEGIN OPENSSH PRIV" + "ATE KEY-----"


@pytest.fixture
def env(tmp_path):
    yml = tmp_path / "images.yml"
    write_images(yml)
    uploads, trees = [], []

    def fetch(repo, branch, commit):
        t = make_tree(tmp_path / f"tree{len(trees)}")
        trees.append(t)
        return commit or SHA, t

    def run(**kw):
        b = kw.pop("backend", None) or FakeBackend(tmp_path / "root")
        args = {"backend": b, "fetch": fetch, "publish": lambda p, n: uploads.append((n, p.read_bytes())),
                "images_path": yml, "marker": "rustc --version", "workdir": tmp_path, "date": "20261212",
                "authorized_keys": "ssh-ed25519 AAAA x", "log": lambda m: None}
        args.update(kw)
        return b, build.build("codex", **args)

    return run, yml, uploads, tmp_path


def test_good_build_publishes_and_records(env):
    run, yml, uploads, tmp = env
    b, name = run()
    assert name == "codex-20261212-aaaaaaa.qcow2"
    e = images.load(yml)["codex"]
    assert e["file"] == name and e["sha256"] == images.sha256_file(tmp / name)
    assert uploads == [(name, b"qcow2-bytes")] and b.smoked == ["rustc --version"] and b.destroyed == ["vm1"]
    # base, then tools, then warm-up, then finish, then export
    runs = [c for c in b.calls if c.startswith(("run", "export"))]
    assert [c.split()[1][:5] for c in runs[:1]] == ["/tmp/"] and runs[-1] == "export"
    assert "test-image/tools.sh" in runs[1] and "test-image/warmup.sh" in runs[2] and "finish" in runs[3]


def test_planted_secret_is_refused(env):
    run, yml, uploads, tmp = env
    for plant in [("home/tester/.env", "X=1"), ("home/tester/k", PEM + "\n" + "b3BlbnNzaC1rZXkt" * 4),
                  ("etc/ssh/ssh_host_ed25519_key", "x"), ("home/tester/t", "tok h" + "vs." + "A" * 30)]:
        with pytest.raises(build.SecretsFound) as ei:
            run(backend=FakeBackend(tmp / "root", plant=plant))
        assert "A" * 30 not in str(ei.value)           # findings name the path, never the secret
        assert uploads == [] and not (tmp / "codex-20261212-aaaaaaa.qcow2").exists()
        assert "file" not in images.load(yml)["codex"]
        (tmp / "root" / plant[0]).unlink()


def test_failed_smoke_keeps_last_good(env):
    run, yml, uploads, tmp = env
    run()
    good = images.load(yml)["codex"]
    with pytest.raises(build.BuildFailed, match="smoke"):
        run(backend=FakeBackend(tmp / "root", smoke_ok=False), date="20261213")
    assert images.load(yml)["codex"] == good and len(uploads) == 1


def test_new_good_build_keeps_previous(env):
    run, yml, _, _ = env
    run()
    first = images.load(yml)["codex"]
    run(date="20261213")
    e = images.load(yml)["codex"]
    assert e["file"].endswith(".qcow2") and e["file"] != first["file"]
    assert e["previous"] == {"file": first["file"], "sha256": first["sha256"]}


def test_same_build_twice_is_a_noop(env):
    run, _, uploads, _ = env
    run()
    _, name = run()
    assert name == "" and len(uploads) == 1


def test_step_failure_destroys_vm_and_publishes_nothing(env):
    run, _, uploads, tmp = env
    b = FakeBackend(tmp / "root", fail_step="warmup.sh")
    with pytest.raises(build.BuildFailed, match="warmup"):
        run(backend=b)
    assert b.destroyed == ["vm1"] and uploads == [] and "export" not in b.calls


def test_bad_contract_never_boots_a_vm(env):
    run, _, _, tmp = env
    b = FakeBackend(tmp / "root")

    def fetch(repo, branch, commit):
        return SHA, make_tree(tmp / "bad", {"tools.sh": "echo hi\n"})
    with pytest.raises(build.BuildFailed, match="contract"):
        run(backend=b, fetch=fetch)
    assert b.calls == []


def test_unapproved_project_refused(env):
    _, yml, _, tmp = env
    with pytest.raises(build.BuildFailed, match="approves"):
        build.build("nope", backend=None, fetch=None, publish=None, images_path=yml, marker="", workdir=tmp,
                    date="d", authorized_keys="k")


def test_multi_repo_image_runs_each_repo_and_names_by_digest(env):
    run, yml, _, _ = env
    write_images(yml, extra_repos=[{"repo": "o/ui", "branch": "main"}])
    b, name = run()
    runs = " ".join(b.calls)
    assert "/opt/src/codex" in runs and "/opt/src/ui" in runs
    assert name.startswith("codex-20261212-") and name != "codex-20261212-aaaaaaa.qcow2"
