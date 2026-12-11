import importlib

import pytest


@pytest.mark.parametrize("pkg", ["broker", "agent", "lease", "builder", "config"])
def test_package_imports(pkg):
    importlib.import_module(pkg)
