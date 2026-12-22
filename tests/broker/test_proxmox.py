import pytest

from broker.providers.proxmox import BudgetExceeded, FenceUnconfirmed, ProxmoxProvider, PveApi
from tests.broker.fake_pve import FakePVE

POOLS = {"codex": {"image": "codex", "min_warm": 1, "idle_min": 15, "marker": "rustc --version"},
         "tripbinder": {"image": "tripbinder", "min_warm": 0, "idle_min": 10, "marker": "flutter --version"}}
BUDGET = {"max_vms": 4, "max_gib": 64, "max_vcpu": 16}
GOOD = {"free_gb": 50, "write_ok": True, "stale_sync": False, "marker_ok": True}


class Clock:
    t = 0.0

    def __call__(self):
        return self.t


@pytest.fixture
def pve():
    return FakePVE(templates=("codex", "tripbinder"))


@pytest.fixture
def clock():
    return Clock()


def prov(pve, clock, **kw):
    kw.setdefault("banner", lambda h, p: True)
    kw.setdefault("probe", lambda m, mk: GOOD)
    api = PveApi(pve.url, "test-broker@pve!broker", "sekret")
    return ProxmoxProvider(api, POOLS, BUDGET, clock=clock, sleep=lambda s: None, **kw)


def test_proxmox_create_clones_into_pool_test_fenced_low_cpuunits_and_started(pve, clock):
    m = prov(pve, clock).create("codex")
    vm = pve.vms[int(m.slot)]
    assert (m.tier, m.pool, vm["pool"], vm["status"], vm["full"]) == ("elastic", "codex", "test", "running", "0")
    cfg = vm["cfg"]
    assert int(cfg["cpuunits"]) < 1024
    assert cfg["net0"] == "virtio=02:54:42:00:00:11,bridge=vmbr0,firewall=1"   # fixed MAC, not the template's
    assert (cfg["nameserver"], cfg["ipconfig0"]) == ("1.1.1.1 9.9.9.9", "ip=dhcp")
    assert pve.fwopt[vm["vmid"]] == {"enable": "1", "dhcp": "1"}
    assert pve.fw[vm["vmid"]] == [{"type": "group", "action": "test-fence", "enable": "1"}]
    assert any(c[1].endswith("/clone") and c[2]["pool"] == "test" for c in pve.calls)


def test_proxmox_wrong_token_is_an_error_and_secret_is_not_in_it(pve, clock):
    p = ProxmoxProvider(PveApi(pve.url, "test-broker@pve!broker", "wrong"), POOLS, BUDGET)
    with pytest.raises(RuntimeError, match="401") as e:
        p.machines()
    assert "wrong" not in str(e.value)


def test_proxmox_health_ok_then_fails_on_banner_and_when_stopped(pve, clock):
    m = prov(pve, clock).create("codex")
    assert prov(pve, clock).health(m).ok
    assert prov(pve, clock, banner=lambda h, p: False).health(m).failed == ("banner",)
    pve.vms[int(m.slot)]["status"] = "stopped"
    assert prov(pve, clock).health(m).failed == ("running",)


def test_proxmox_machines_lists_clones_with_pool_and_ip(pve, clock):
    p = prov(pve, clock)
    p.create("tripbinder")
    (m,) = p.machines()
    assert (m.tier, m.pool, m.host.startswith("10.9.0.")) == ("elastic", "tripbinder", True)


def test_proxmox_destroy_removes_the_vm(pve, clock):
    p = prov(pve, clock)
    m = p.create("codex")
    p.destroy(m)
    assert pve.clones() == [] and p.machines() == []


@pytest.mark.parametrize("budget,why", [({"max_vms": 2, "max_gib": 64, "max_vcpu": 16}, "vms"),
                                        ({"max_vms": 4, "max_gib": 32, "max_vcpu": 16}, "gib"),
                                        ({"max_vms": 4, "max_gib": 64, "max_vcpu": 8}, "vcpu")])
def test_proxmox_refuses_past_the_budget_before_cloning(pve, clock, budget, why):
    p = prov(pve, clock)
    p.budget = budget
    p.create("codex")
    p.create("codex")
    n = len(pve.clones())
    with pytest.raises(BudgetExceeded):
        p.create("codex")
    assert len(pve.clones()) == n


def test_proxmox_failed_start_leaves_no_clone(pve, clock):
    pve.fail_start = True
    with pytest.raises(RuntimeError, match="failed"):
        prov(pve, clock).create("codex")
    assert pve.clones() == []


def test_proxmox_net0_firewall_flag_is_not_duplicated_when_the_template_has_it(pve, clock):
    pve.vms[200]["cfg"]["net0"] += ",firewall=0"
    vm = pve.vms[int(prov(pve, clock).create("codex").slot)]
    assert vm["cfg"]["net0"].count("firewall=") == 1 and vm["cfg"]["net0"].endswith("firewall=1")


@pytest.mark.parametrize("dropped", ["net0", "nameserver", "ipconfig0", "cpuunits", "enable", "dhcp", "rule"])
def test_proxmox_clone_whose_fence_cannot_be_confirmed_is_destroyed_and_refused(pve, clock, dropped):
    pve.ignore = (dropped,)
    p = prov(pve, clock)
    with pytest.raises(FenceUnconfirmed):
        p.create("codex")
    assert pve.clones() == [] and p.idle_since == {}


def test_proxmox_unknown_template_is_an_error(pve, clock):
    pve.vms = {k: v for k, v in pve.vms.items() if v["name"] != "tripbinder"}
    with pytest.raises(RuntimeError, match="no template"):
        prov(pve, clock).create("tripbinder")


def test_proxmox_idle_vm_is_destroyed_after_idle_min_not_before(pve, clock):
    p = prov(pve, clock)
    p.create("tripbinder")   # idle_min 10, min_warm 0
    clock.t = 9 * 60
    assert p.reap_idle(set()) == [] and len(pve.clones()) == 1
    clock.t = 10 * 60
    assert len(p.reap_idle(set())) == 1 and pve.clones() == []


def test_proxmox_leased_vm_is_never_idle_and_its_clock_restarts_on_release(pve, clock):
    p = prov(pve, clock)
    m = p.create("tripbinder")
    clock.t = 30 * 60
    assert p.reap_idle({m.name}) == [] and len(pve.clones()) == 1
    assert p.reap_idle(set()) == []      # released at 30 min: the idle clock starts here
    clock.t = 39 * 60
    assert p.reap_idle(set()) == []
    clock.t = 40 * 60
    assert len(p.reap_idle(set())) == 1


def test_proxmox_min_warm_keeps_the_newest_idle_vm_of_the_pool(pve, clock):
    p = prov(pve, clock)
    a = p.create("codex")
    clock.t = 60
    b = p.create("codex")
    clock.t = 3600
    assert p.reap_idle(set()) == [a.name]   # codex min_warm 1: the longest idle goes, one stays
    assert [m.name for m in p.machines()] == [b.name]
    clock.t = 7200
    assert p.reap_idle(set()) == []


def test_proxmox_sweep_on_start_destroys_every_clone_without_a_lease(pve, clock):
    pve.add_clone(9100, "tb-codex-9100")
    pve.add_clone(9101, "tb-codex-9101")
    pve.add_clone(9102, "tb-tripbinder-9102", status="stopped")
    pve.add_clone(9800, "tb-build")    # the image builder's VMs share pool test and are not the broker's
    pve.add_clone(9801, "tb-smoke")
    p = prov(pve, clock)
    gone = p.sweep({"tb-codex-9101"})
    assert sorted(gone) == ["tb-codex-9100", "tb-tripbinder-9102"]
    assert [v["name"] for v in pve.clones()] == ["tb-codex-9101", "tb-build", "tb-smoke"]
    assert [m.name for m in p.machines()] == ["tb-codex-9101"]   # nor do they count as machines or budget
    assert pve.vms[100]["name"] == "service-vm"   # nothing outside pool test is touched


def test_proxmox_ids_and_macs_repeat_so_the_dhcp_reservations_hold(pve, clock):
    p = prov(pve, clock)
    a, b = p.create("codex"), p.create("codex")
    assert (a.slot, b.slot) == ("9100", "9101")
    assert pve.vms[9101]["cfg"]["net0"].startswith("virtio=02:54:42:00:00:12,")
    p.destroy(a)
    c = p.create("codex")   # the freed id and its MAC come back; no new DHCP lease
    assert c.slot == "9100" and pve.vms[9100]["cfg"]["net0"].startswith("virtio=02:54:42:00:00:11,")
