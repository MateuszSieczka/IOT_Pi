"""Build the Gizmo Windows desktop package (PyInstaller + portable ZIP + Inno Setup installer).

Usage:
    python packaging/build_windows.py
    python packaging/build_windows.py --skip-ui
    python packaging/build_windows.py --expected-version 0.2.0 --require-installer
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Final

REPO_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
WEB_UI_DIR: Final[Path] = REPO_ROOT / "web_ui"
SPEC_FILE: Final[Path] = REPO_ROOT / "packaging" / "pyinstaller" / "gizmo.spec"
ISS_FILE: Final[Path] = REPO_ROOT / "packaging" / "windows" / "gizmo.iss"
BUILD_DIR: Final[Path] = REPO_ROOT / "build"
DIST_APP_DIR: Final[Path] = REPO_ROOT / "dist" / "Gizmo"
RELEASE_DIR: Final[Path] = REPO_ROOT / "dist" / "release"

SEMVER_RE: Final[re.Pattern[str]] = re.compile(r"^(\d+)\.(\d+)\.(\d+)(?:[-+].*)?$")


def read_project_version() -> str:
    data = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    version = data.get("project", {}).get("version")
    if not isinstance(version, str) or not version.strip():
        raise RuntimeError("Could not read [project].version from pyproject.toml")
    return version.strip()


def parse_version_quad(version: str) -> tuple[int, int, int, int]:
    match = SEMVER_RE.match(version)
    if not match:
        raise ValueError(f"Unsupported semantic version: {version!r} (expected MAJOR.MINOR.PATCH)")
    return int(match.group(1)), int(match.group(2)), int(match.group(3)), 0


def write_version_info_file(version: str, output_path: Path) -> Path:
    """Generate a PyInstaller VSVersionInfo resource file for Gizmo.exe."""
    quad = parse_version_quad(version)
    quad_str = ", ".join(str(part) for part in quad)
    content = f"""# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=({quad_str}),
    prodvers=({quad_str}),
    mask=0x3F,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        '040904B0',
        [
          StringStruct('CompanyName', 'Gizmo IoT'),
          StringStruct('FileDescription', 'Gizmo Desktop Controller'),
          StringStruct('FileVersion', '{version}'),
          StringStruct('InternalName', 'Gizmo'),
          StringStruct('OriginalFilename', 'Gizmo.exe'),
          StringStruct('ProductName', 'Gizmo'),
          StringStruct('ProductVersion', '{version}'),
        ]
      )
    ]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    return output_path


def run_step(cmd: list[str], cwd: Path = REPO_ROOT, env: dict[str, str] | None = None) -> None:
    print(f"\n==> Running: {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, cwd=cwd, env=env, check=True)


def build_web_ui() -> None:
    npm = shutil.which("npm.cmd") or shutil.which("npm")
    if npm is None:
        raise RuntimeError("npm not found on PATH. Install Node.js or pass --skip-ui.")
    lockfile = WEB_UI_DIR / "package-lock.json"
    install_cmd = [npm, "ci"] if lockfile.is_file() else [npm, "install"]
    run_step(install_cmd, cwd=WEB_UI_DIR)
    run_step([npm, "run", "build"], cwd=WEB_UI_DIR)


def build_pyinstaller_bundle(version: str) -> Path:
    version_file = write_version_info_file(version, BUILD_DIR / "version_info.txt")
    env = os.environ.copy()
    env["GIZMO_VERSION_FILE"] = str(version_file)
    run_step(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            str(SPEC_FILE),
        ],
        cwd=REPO_ROOT,
        env=env,
    )
    exe_path = DIST_APP_DIR / "Gizmo.exe"
    if not exe_path.is_file():
        raise RuntimeError(f"PyInstaller finished, but {exe_path} was not created.")
    return exe_path


def _pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def smoke_test_executable(exe_path: Path) -> None:
    """Start the frozen Gizmo.exe headlessly and verify API + Alembic + bundled Web UI."""
    port = _pick_free_port()
    with tempfile.TemporaryDirectory(prefix="gizmo-smoke-") as tmp_dir:
        tmp = Path(tmp_dir)
        log_file = tmp / "gizmo_smoke.log"
        proc = subprocess.Popen(
            [
                str(exe_path),
                "--headless",
                "--api-port",
                str(port),
                "--db",
                str(tmp / "gizmo.db"),
                "--config",
                str(tmp / "gizmo.toml"),
                "--log-file",
                str(log_file),
            ],
            cwd=tmp,
        )
        try:
            base_url = f"http://127.0.0.1:{port}"
            deadline = time.monotonic() + 20.0
            last_error: str = "timed out"
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    log_tail = log_file.read_text(encoding="utf-8", errors="replace") if log_file.is_file() else ""
                    raise RuntimeError(
                        f"Gizmo.exe exited prematurely with code {proc.returncode}.\n{log_tail}"
                    )
                try:
                    with urllib.request.urlopen(f"{base_url}/api/status", timeout=1.0) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                        if resp.status == 200 and "broker_host" in data:
                            break
                except (OSError, ValueError, urllib.error.URLError) as exc:
                    last_error = str(exc)
                    time.sleep(0.25)
            else:
                log_tail = log_file.read_text(encoding="utf-8", errors="replace") if log_file.is_file() else ""
                raise RuntimeError(f"Smoke test failed waiting for /api/status: {last_error}\n{log_tail}")

            with urllib.request.urlopen(f"{base_url}/", timeout=2.0) as resp:
                html = resp.read().decode("utf-8", errors="replace")
                if resp.status != 200 or 'id="root"' not in html:
                    raise RuntimeError("Smoke test failed: bundled Web UI index.html was not served.")

            print(f"==> Smoke test passed ({exe_path.name} served API + Web UI on port {port})")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5.0)


def create_portable_zip(version: str) -> Path:
    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = RELEASE_DIR / f"Gizmo-{version}-win64-portable.zip"
    if zip_path.exists():
        zip_path.unlink()

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for item in sorted(DIST_APP_DIR.rglob("*")):
            if item.is_file():
                arcname = Path("Gizmo") / item.relative_to(DIST_APP_DIR)
                zf.write(item, arcname.as_posix())

    print(f"==> Created portable archive: {zip_path}")
    return zip_path


def find_inno_setup() -> Path | None:
    on_path = shutil.which("ISCC.exe") or shutil.which("iscc")
    if on_path:
        return Path(on_path)

    candidates = [
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
        Path.home() / "AppData" / "Local" / "Programs" / "Inno Setup 6" / "ISCC.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def build_inno_installer(version: str, require: bool) -> Path | None:
    iscc = find_inno_setup()
    if iscc is None:
        msg = "Inno Setup (ISCC.exe) not found; skipping Windows installer build."
        if require:
            raise RuntimeError(msg)
        print(f"==> WARNING: {msg}")
        return None

    RELEASE_DIR.mkdir(parents=True, exist_ok=True)
    run_step([str(iscc), f"/DAppVersion={version}", str(ISS_FILE)], cwd=REPO_ROOT)
    installer = RELEASE_DIR / f"Gizmo-Setup-{version}-win64.exe"
    if not installer.is_file():
        raise RuntimeError(f"Inno Setup finished, but {installer} was not created.")
    print(f"==> Created Windows installer: {installer}")
    return installer


def write_checksums(artifacts: list[Path]) -> Path:
    checksums_path = RELEASE_DIR / "SHA256SUMS.txt"
    lines: list[str] = []
    for artifact in artifacts:
        digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
        lines.append(f"{digest}  {artifact.name}")
    checksums_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"==> Wrote checksums: {checksums_path}")
    return checksums_path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build Gizmo Windows release artifacts.")
    parser.add_argument(
        "--expected-version",
        default=None,
        help="Verify pyproject.toml version matches this value (e.g. from a git tag).",
    )
    parser.add_argument(
        "--skip-ui",
        action="store_true",
        help="Skip building web_ui (requires an existing web_ui/dist).",
    )
    parser.add_argument(
        "--skip-smoke-test",
        action="store_true",
        help="Skip launching the built Gizmo.exe to verify startup.",
    )
    parser.add_argument(
        "--require-installer",
        action="store_true",
        help="Fail if Inno Setup (ISCC.exe) is not installed.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    if sys.platform != "win32":
        raise SystemExit("Windows packaging must run on Windows.")

    args = parse_args(argv)
    version = read_project_version()
    if args.expected_version and args.expected_version != version:
        raise SystemExit(
            f"Version mismatch: tag expects {args.expected_version!r}, "
            f"but pyproject.toml has {version!r}."
        )

    print(f"==> Building Gizmo {version} for Windows (x64)")

    if not args.skip_ui:
        build_web_ui()

    exe_path = build_pyinstaller_bundle(version)

    if not args.skip_smoke_test:
        smoke_test_executable(exe_path)

    artifacts: list[Path] = [create_portable_zip(version)]
    installer = build_inno_installer(version, require=args.require_installer)
    if installer is not None:
        artifacts.append(installer)
    write_checksums(artifacts)

    print("\n==> Build complete:")
    for item in (*artifacts, RELEASE_DIR / "SHA256SUMS.txt"):
        size_mb = item.stat().st_size / (1024 * 1024)
        print(f"    - {item.relative_to(REPO_ROOT)} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
