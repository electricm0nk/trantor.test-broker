import pytest

from agent.guests import Virsh


def runner(table):
    def run(argv):
        return table[tuple(argv)]
    return run


def test_running_and_memory(tmp_path):
    v = Virsh(tmp_path, run=runner({
        ("virsh", "-c", "qemu:///session", "domstate", "test-01"): "running\n",
        ("virsh", "-c", "qemu:///session", "dommemstat", "test-01"): "actual 16777216\nrss 7602176\n",
    }))
    assert v.running("test-01") is True
    assert v.memory_gib("test-01") == pytest.approx(7602176 / 1024 / 1024)


def test_not_running_has_no_memory(tmp_path):
    v = Virsh(tmp_path, run=runner({("virsh", "-c", "qemu:///session", "domstate", "test-02"): "shut off\n"}))
    assert v.running("test-02") is False
    assert v.memory_gib("test-02") == 0.0


def test_image_is_backing_file_basename(tmp_path):
    (tmp_path / "test-01.qcow2").write_bytes(b"x")
    v = Virsh(tmp_path, run=runner({
        ("qemu-img", "info", "--output=json", str(tmp_path / "test-01.qcow2")):
            '{"backing-filename": "/var/lib/vm-images/codex-1.qcow2"}',
    }))
    assert v.image("test-01") == "codex-1.qcow2"
    assert v.image("test-02") is None  # no overlay


def test_overlay_sizes(tmp_path):
    (tmp_path / "test-01.qcow2").write_bytes(b"x" * 8192)
    v = Virsh(tmp_path, run=runner({}))
    assert v.overlay_free_gb("test-01") > 0
    assert v.overlay_used_gb("test-01") > 0
    assert v.overlay_used_gb("test-02") == 0.0
