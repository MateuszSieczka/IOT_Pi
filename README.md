# Gizmo (`IOT_Pi`)

Physical desk device built on **Raspberry Pi 4**. It plays music from Spotify on its own and, linked over **MQTT** with a **Windows PC daemon**, also controls the computer. A minimal **React + TypeScript** control panel manages both.

## Architecture

- `shared/` — MQTT topic contract (`gizmo/...`), JSON payload models, `paho-mqtt` 2.x client wrapper, and the SQLite + Alembic base used by both devices.
- `pc_daemon/` — Windows background daemon: SQLAlchemy 2.0 + Alembic SQLite database, Win32 `SetWinEventHook` active-window watcher, single-queue state engine, non-blocking `ActionDispatcher` (`keyboard`, `audio`, `delay`), FastAPI REST/OpenAPI + WebSocket server (`http://127.0.0.1:8765`), and `pystray` system tray icon.
- `web_ui/` — Minimal React + TypeScript MVVM control panel with a sidebar (profiles & RFID cards, macros/automations/apps, Spotify, live device status, and broker settings).
- `pi_device/` — Raspberry Pi 4 Mini-OS (`GizmoApp` registry, 3-zone 96×64 Pillow OLED renderer, `AppSwitcher` overlay, debounced GPIO buttons, interrupt-driven quadrature encoder, MFRC522 RFID, `luma.oled` SSD1331 driver without GPIO 18 conflict, and Tkinter `--sim` simulator) with profiles and RFID card recognition, the Spotify client, mood-based recommendations, and their own SQLite database; see `docs/spotify.md`.
- `mosquitto_local.conf` — Mosquitto 2.x broker config (`0.0.0.0:1883`, anonymous).
- `scripts/run_pi.sh` — Lab RPi 4 launcher (provisions standalone Python 3.11 via `uv`, installs `.[pi]` dependencies, starts local Mosquitto, prints RPi IP, stops/restores `ip-oled.service`, runs `pi_device`).
- `packaging/` — Windows desktop build pipeline (native `pywebview` / Edge WebView2 shell, PyInstaller `--onedir` spec, Inno Setup 6 installer, and GitHub Actions CI/Release workflows).

## Setup (Windows — Development)

```powershell
uv venv --python 3.11
uv pip install -e ".[pc,pi,dev,build]"

# Build Web UI (served directly by pc_daemon and bundled into the desktop app)
cd web_ui
npm install
npm run build
cd ..
```

## Running

### With Raspberry Pi 4 (Mosquitto on RPi)

1. **On Raspberry Pi 4:**
   ```bash
   ./scripts/run_pi.sh
   ```
   The script automatically provisions standalone Python 3.11 via `uv` into `.venv` (so system Python 3.9 on RPi OS Bullseye stays untouched), installs `.[pi]` dependencies (`paho-mqtt`, `pydantic`, `httpx`, `SQLAlchemy`, `alembic`, `Pillow`, `luma.oled`, `RPi.GPIO`, `spidev`, `mfrc522`), starts local Mosquitto (`0.0.0.0:1883`), prints the RPi IP address, and launches `pi_device`.
2. **On Windows (end-user app):**
   Download `Gizmo-Setup-<version>-win64.exe` (or `Gizmo-<version>-win64-portable.zip`) from **GitHub Releases** and launch **Gizmo**.
   *(From source: run `.venv\Scripts\python -m pc_daemon` or `.venv\Scripts\gizmo-pc.exe`; pass `--browser` to use the system browser instead of the native WebView2 window, or `--start-minimized` to start hidden in the tray.)*
   Enter the RPi IP in **RPi Broker IP** and click **Connect** (saved to `%LOCALAPPDATA%\Gizmo\gizmo.toml` in packaged builds, or `gizmo.toml` in dev).

### Packaging & Releases (Windows)

Build locally (PyInstaller bundle + end-to-end smoke test + portable ZIP + Inno Setup installer if `ISCC.exe` is installed):
```powershell
.venv\Scripts\python packaging\build_windows.py
```

Publish an automated GitHub Release (CI builds the React UI, runs `ruff` + `pytest`, packages `Gizmo.exe`, builds the Inno Setup installer and portable ZIP, and uploads `SHA256SUMS.txt`):
1. Bump `version` in `pyproject.toml` (e.g. `0.2.0`) and commit to `main`.
2. Tag and push:
   ```powershell
   git tag v0.2.0
   git push origin main --tags
   ```

### Local Testing on Windows (`--sim`)

```powershell
mosquitto -c mosquitto_local.conf
.venv\Scripts\gizmo-pc.exe
.venv\Scripts\gizmo-sim.exe
```

Add `--spotify-mock` to `gizmo-sim.exe` to try the Spotify app without a Premium account; playing needs neither the broker nor `gizmo-pc.exe`, but logging in does, as in reality. An optional scenario (`ready`, `idle-devices`, `no-devices`, `unlinked`, `no-internet`) selects the starting situation.

OpenAPI interactive docs are available at `http://127.0.0.1:8765/docs`.

## Tests and checks

CI runs the same commands on every pull request:

```powershell
.venv\Scripts\ruff check .
.venv\Scripts\mypy
.venv\Scripts\pytest
```

