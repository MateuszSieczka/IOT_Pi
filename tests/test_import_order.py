import subprocess
import sys

import pytest


@pytest.mark.parametrize(
    "module",
    ["pc_daemon.engine", "pc_daemon.spotify", "pc_daemon.api", "pi_device.apps", "pi_device.ui"],
)
def test_module_imports_first_without_circular_import(module: str) -> None:
    # A fresh interpreter is required: within pytest other tests have already imported everything.
    result = subprocess.run(
        [sys.executable, "-c", f"import {module}"], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
