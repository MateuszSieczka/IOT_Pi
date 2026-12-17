import subprocess
import sys

import pytest


@pytest.mark.parametrize(
    "module",
    [
        "pc_daemon.engine",
        "pc_daemon.spotify.account",
        "pc_daemon.api",
        "pi_device.apps",
        "pi_device.spotify.system",
        "pi_device.config",
        "pi_device.apps.views",
        "pi_device.shell",
        "pi_device.ui.layout",
    ],
)
def test_module_imports_first_without_circular_import(module: str) -> None:
    # A fresh interpreter is required: within pytest other tests have already imported everything.
    result = subprocess.run(
        [sys.executable, "-c", f"import {module}"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr


def test_ui_layer_does_not_depend_on_other_layers() -> None:
    # Loading every ui module also reveals dependencies pulled in indirectly
    script = """
import importlib, pkgutil, sys
import pi_device.ui
for module in pkgutil.walk_packages(pi_device.ui.__path__, "pi_device.ui."):
    importlib.import_module(module.name)
print(*(name for name in sys.modules if name.startswith(("pi_device.", "shared"))))
"""
    result = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, check=True
    )
    loaded = result.stdout.split()
    assert "pi_device.ui.layout.carousel" in loaded
    allowed = ("pi_device.ui", "pi_device.color", "pi_device.assets")
    assert [name for name in loaded if not name.startswith(allowed)] == []
