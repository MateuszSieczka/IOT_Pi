import ast
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


def _run_python(script: str) -> str:
    # A fresh interpreter is required: within pytest other tests have already imported everything.
    result = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def _direct_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            imports.add(node.module)
    return imports


def _python_files(rel_paths: tuple[str, ...]) -> list[Path]:
    files: list[Path] = []
    for rel in rel_paths:
        target = REPO_ROOT / rel
        if target.is_dir():
            files.extend(sorted(target.rglob("*.py")))
        elif target.is_file():
            files.append(target)
    return files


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


@pytest.mark.parametrize(
    ("sources", "forbidden"),
    [
        # Pi runtime uses services, never storage directly.
        (
            ("pi_device/profiles.py", "pi_device/device.py", "pi_device/spotify", "pi_device/apps"),
            ("pi_device.storage",),
        ),
        # Pi services go through repositories, never ORM directly.
        (("pi_device/services",), ("pi_device.storage.orm",)),
        # Pi repositories do not depend on services or runtime.
        (
            ("pi_device/storage/repositories",),
            (
                "pi_device.services",
                "pi_device.spotify",
                "pi_device.profiles",
                "pi_device.device",
                "pi_device.apps",
            ),
        ),
        # PC API and engine use services / snapshots, never storage directly.
        (("pc_daemon/api", "pc_daemon/engine.py"), ("pc_daemon.storage",)),
        # PC services go through repositories, never ORM directly.
        (("pc_daemon/services",), ("pc_daemon.storage.orm",)),
        # PC repositories do not depend on services, API, or engine.
        (
            ("pc_daemon/storage/repositories",),
            ("pc_daemon.services", "pc_daemon.api", "pc_daemon.engine"),
        ),
    ],
)
def test_persistence_layers_stay_one_way(
    sources: tuple[str, ...], forbidden: tuple[str, ...]
) -> None:
    files = _python_files(sources)
    assert files, f"No Python files matched {sources}"
    violations = [
        f"{path.relative_to(REPO_ROOT)} imports {mod}"
        for path in files
        for mod in sorted(_direct_imports(path))
        if any(mod == prefix or mod.startswith(f"{prefix}.") for prefix in forbidden)
    ]
    assert violations == []
