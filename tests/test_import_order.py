import subprocess
import sys

import pytest


def _run_python(script: str) -> str:
    # A fresh interpreter is required: within pytest other tests have already imported everything.
    result = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


@pytest.mark.parametrize("program", ["pc_daemon.__main__", "pi_device.__main__"])
def test_program_imports_without_a_cycle(program: str) -> None:
    _run_python(f"import {program}")


def test_ui_layer_does_not_depend_on_other_layers() -> None:
    # Loading every ui module also reveals dependencies pulled in indirectly
    loaded = _run_python("""
import importlib, pkgutil, sys
import pi_device.ui
for module in pkgutil.walk_packages(pi_device.ui.__path__, "pi_device.ui."):
    importlib.import_module(module.name)
print(*(name for name in sys.modules if name.startswith(("pi_device.", "shared"))))
""").split()
    assert "pi_device.ui.layout.carousel" in loaded
    allowed = ("pi_device.ui", "pi_device.color", "pi_device.assets")
    assert [name for name in loaded if not name.startswith(allowed)] == []
