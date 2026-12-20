import pytest

from builder import contract, images, scan
from tests.builder.fakes import GOOD, make_tree

PEM = "-----BEGIN RSA PRIV" + "ATE KEY-----"


def test_shipped_images_yml_is_valid():
    assert images.validate(images.load()) == []


def test_images_validation():
    assert images.validate({"codex": {"repo": "r", "branch": "b", "providers": ["terminus"], "file": "codex-1-a.qcow2"}})
    assert images.validate({"codex": {"repo": "r", "branch": "b", "providers": ["laptop"]}})
    assert images.validate({"codex": {"repo": "r", "branch": "b", "providers": ["proxmox"], "file": "tripbinder-1-a.qcow2", "sha256": "x"}})


def test_scan_clean_tree_and_allowances(tmp_path):
    (tmp_path / "home").mkdir()
    (tmp_path / "home/.env.example").write_text("A=1")
    (tmp_path / "home/notes.txt").write_text("nothing here")
    (tmp_path / "usr/share/x").mkdir(parents=True)
    (tmp_path / "usr/share/x/k.pem").write_text(PEM)   # vendor fixture: skipped for content
    (tmp_path / "home/.cargo/registry/src").mkdir(parents=True)
    (tmp_path / "home/.cargo/registry/src/t.pem").write_text(PEM)
    assert scan.scan_tree(tmp_path) == []


@pytest.mark.parametrize("path,text", [("home/.env", "A=1"), ("home/.env.production", "A=1"), ("root/.ssh/id_ed25519", ""),
                                       ("home/a/b.sh", "export T=gh" + "p_" + "x" * 36), ("home/c", "AKIA" + "A" * 16),
                                       ("home/.npmrc", "//r/:_authToken=abc123"), ("etc/x", "Authorization: Bearer " + "a" * 30)])
def test_scan_finds(tmp_path, path, text):
    p = tmp_path / path
    p.parent.mkdir(parents=True)
    p.write_text(text)
    assert len(scan.scan_tree(tmp_path)) == 1
    assert scan.scan_tree(tmp_path, allow=[path]) == []


def test_scan_ignores_symlinks_out_of_root(tmp_path):
    (tmp_path / "r").mkdir()
    (tmp_path / "secret").write_text(PEM)
    (tmp_path / "r/l").symlink_to(tmp_path / "secret")
    assert scan.scan_tree(tmp_path / "r") == []


def test_contract_good_and_bad(tmp_path):
    t = make_tree(tmp_path / "ok")
    assert contract.check(t / "test-image") == []
    assert contract.run_check_sh(t / "test-image") == []
    for name, bad, msg in [("versions.env", "RUST_VERSION=stable\n", "exact version"),
                           ("versions.env", "rust=1.96\n", "want NAME_VERSION"),
                           ("tools.sh", "#!/usr/bin/env bash\necho versions.env\n", "pipefail"),
                           ("tools.sh", "#!/usr/bin/env bash\nset -euo pipefail\n", "read versions.env")]:
        d = make_tree(tmp_path / f"bad-{name}-{len(msg)}", {**GOOD, name: bad})
        assert any(msg in e for e in contract.check(d / "test-image")), (name, msg)
    assert contract.check(tmp_path / "ok" / "nope") == [f"missing {n}" for n in contract.REQUIRED]


def test_check_sh_failure_is_reported(tmp_path):
    t = make_tree(tmp_path / "t", {**GOOD, "check.sh": "#!/usr/bin/env bash\nset -euo pipefail\necho drift >&2\nexit 3\n"})
    assert "exit 3" in contract.run_check_sh(t / "test-image")[0]


def test_image_file_naming():
    assert images.image_file("codex", "20261212", {"o/codex": "abcdef0123"}) == "codex-20261212-abcdef0.qcow2"
    a = images.image_file("fourdogs", "20261212", {"o/a": "1", "o/b": "2"})
    assert a == images.image_file("fourdogs", "20261212", {"o/b": "2", "o/a": "1"}) and a != images.image_file("fourdogs", "20261212", {"o/a": "1", "o/b": "3"})


def test_cli_check_exit_codes(tmp_path):
    import subprocess
    import sys
    good = make_tree(tmp_path / "g")
    bad = make_tree(tmp_path / "b", {**GOOD, "versions.env": "A_VERSION=latest\n"})
    run = lambda d: subprocess.run([sys.executable, "-m", "builder", "check", str(d / "test-image")], capture_output=True, check=False).returncode
    assert (run(good), run(bad)) == (0, 1)


KEY_MARK = "-----BEGIN OPENSSH PRIVATE" + " KEY-----"


@pytest.mark.parametrize("text,found", [
    (KEY_MARK + "\n" + "b3BlbnNzaC1rZXktdjEA" * 4 + "\n", 1),                                 # a key: marker and body
    ("-----BEGIN RSA PRIVATE" + " KEY-----\nProc-Type: 4,ENCRYPTED\nDEK-Info: AES\n\n" + "A" * 64, 1),   # old format with headers
    ("\0" + KEY_MARK + "\0-----END OPENSSH PRIVATE" + " KEY-----\0", 0),                     # the marker inside a program (ssh, libgnutls)
    (KEY_MARK + "\n\0\0%s\n", 0),
    ("Q" * 8 + "AKIA" + "B" * 16 + "Z" * 8, 0),                                              # capitals in a binary table
])
def test_scan_wants_a_key_body_not_only_the_marker(tmp_path, text, found):
    (tmp_path / "usr/bin").mkdir(parents=True)
    (tmp_path / "usr/bin/x").write_bytes(text.encode())
    assert len(scan.scan_tree(tmp_path)) == found


def test_scan_stock_cmake_pfx_is_not_a_finding(tmp_path):
    (tmp_path / "usr/share/cmake").mkdir(parents=True)
    (tmp_path / "usr/share/cmake/Windows_TemporaryKey.pfx").write_bytes(b"x")
    (tmp_path / "usr/share/cmake/mine.pfx").write_bytes(b"x")
    assert scan.scan_tree(tmp_path) == ["/usr/share/cmake/mine.pfx: secret file name"]
