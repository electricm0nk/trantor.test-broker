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
        ("qemu-img", "info", "-U", "--output=json", str(tmp_path / "test-01.qcow2")):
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


def test_reset_commands_are_fixed_argument_lists(tmp_path):
    from agent.guests import Virsh
    seen = []
    v = Virsh(tmp_path, image_dir="/var/lib/images", do=seen.append)
    (tmp_path / "test-01.qcow2").write_text("old")
    v.power_off("test-01")
    v.recreate_overlay("test-01", "codex-a.qcow2")
    v.start("test-01")
    assert seen == [
        ["virsh", "-c", "qemu:///session", "destroy", "test-01"],
        ["qemu-img", "create", "-f", "qcow2", "-F", "qcow2", "-b", "/var/lib/images/codex-a.qcow2",
         str(tmp_path / "test-01.qcow2")],
        ["virsh", "-c", "qemu:///session", "start", "test-01"],
    ]
    assert not (tmp_path / "test-01.qcow2").exists()  # old overlay removed before create (create is faked here)


GOLD = "/home/vm-runner/images/gold-codex-0123456789ab.qcow2"


def test_slot_config_sets_overlay_path_and_size(tmp_path):
    seen = []
    slots = {"test-01": {"disk": "guests/test-01/disk.qcow2", "size_gib": 160}}
    v = Virsh(tmp_path, images={"codex-gold": GOLD}, slots=slots, do=seen.append, run=runner({}))
    v.recreate_overlay("test-01", "codex-gold")
    assert seen == [["qemu-img", "create", "-f", "qcow2", "-F", "qcow2", "-b", GOLD,
                     str(tmp_path / "guests/test-01/disk.qcow2"), "160G"]]


def test_recreate_never_shrinks(tmp_path):
    p = tmp_path / "guests/test-01/disk.qcow2"
    p.parent.mkdir(parents=True)
    p.write_bytes(b"x")
    big = 160 * 2**30
    v = Virsh(tmp_path, images={"g": GOLD}, slots={"test-01": {"disk": "guests/test-01/disk.qcow2", "size_gib": 80}},
              do=lambda a: None,
              run=runner({("qemu-img", "info", "-U", "--output=json", str(p)): f'{{"virtual-size": {big}}}'}))
    with pytest.raises(RuntimeError, match="shrink"):
        v.recreate_overlay("test-01", "g")
    assert p.exists()  # refused before anything was deleted


def test_image_id_is_approved_name_for_the_backing_file(tmp_path):
    p = tmp_path / "guests/test-01/disk.qcow2"
    p.parent.mkdir(parents=True)
    p.write_bytes(b"x")
    info = {("qemu-img", "info", "-U", "--output=json", str(p)): f'{{"backing-filename": "{GOLD}"}}'}
    slots = {"test-01": {"disk": "guests/test-01/disk.qcow2"}}
    assert Virsh(tmp_path, images={"codex-gold": GOLD}, slots=slots, run=runner(info)).image("test-01") == "codex-gold"
    # a backing file that is not approved reports its file name
    assert Virsh(tmp_path, images={}, slots=slots, run=runner(info)).image("test-01") == GOLD.rsplit("/", 1)[1]
