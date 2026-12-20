import copy
import subprocess
import sys
from pathlib import Path

import yaml

from config.check import check_dir, check_machines, check_pools

CONF = Path(__file__).resolve().parents[2] / "config"
POOLS = yaml.safe_load((CONF / "pools.yml").read_text())


def test_shipped_config_is_valid():
    assert check_dir(CONF) == []


def test_cli_exit_code():
    r = subprocess.run([sys.executable, "-m", "config.check"], check=False, cwd=CONF.parent)
    assert r.returncode == 0


def test_shipped_pools_and_guests():
    assert set(POOLS["pools"]) == {"codex", "tripbinder", "fourdogs"}
    machines = yaml.safe_load((CONF / "machines.yml").read_text())
    assert [m["name"] for m in machines["fast"]] == ["test-01", "test-02"]
    assert check_machines(machines) == []


def test_rejects_unknown_tier():
    d = copy.deepcopy(POOLS)
    d["pools"]["codex"]["tiers"] = ["fast", "burst"]
    assert any("unknown tier" in e for e in check_pools(d))


def test_rejects_missing_image():
    d = copy.deepcopy(POOLS)
    del d["pools"]["codex"]["image"]
    assert any("missing image" in e for e in check_pools(d))


def test_rejects_budget_over_64_gib():
    d = copy.deepcopy(POOLS)
    d["elastic_budget"]["max_gib"] = 65
    assert any("over 64" in e for e in check_pools(d))


def test_rejects_duplicate_machine():
    assert check_machines({"fast": [{"name": "a"}, {"name": "a"}]})


def test_guest_user_is_ubuntu_on_the_gold_image_tester_on_a_built_image_and_validated():
    assert POOLS["pools"]["codex"]["guest_user"] == "ubuntu" and POOLS["pools"]["tripbinder"]["guest_user"] == "tester"
    d = copy.deepcopy(POOLS)
    d["pools"]["codex"]["guest_user"] = ""
    assert any("guest_user" in e for e in check_pools(d))
