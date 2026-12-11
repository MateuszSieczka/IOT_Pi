# Gizmo (`IOT_Pi`)

Physical desk controller built on **Raspberry Pi 4** communicating over **MQTT** with a **Windows PC daemon** and a minimal **React + TypeScript** control panel.

## Architecture

- `shared/` — MQTT topic contract (`gizmo/...`), JSON payload dataclasses, and `paho-mqtt` 2.x client wrapper.
- `pc_daemon/` — Windows background daemon: SQLAlchemy 2.0 + Alembic SQLite database, Win32 `SetWinEventHook` active-window watcher, single-queue state engine, non-blocking `ActionDispatcher` (`keyboard`, `audio`, `delay`), FastAPI REST/OpenAPI + WebSocket server (`http://127.0.0.1:8765`), and `pystray` system tray icon.
- `web_ui/` — Minimal React + TypeScript MVVM control panel (broker IP connection, live status & RFID, profiles, apps, mappings/macros, automations).
- `pi_device/` — Raspberry Pi 4 Mini-OS (`GizmoApp` registry, 3-zone 96×64 Pillow OLED renderer, `AppSwitcher` overlay, interrupt-driven GPIO buttons & quadrature encoder, MFRC522 RFID, `luma.oled` SSD1331 driver without GPIO 18 conflict, and Tkinter `--sim` simulator).
- `mosquitto_local.conf` — Mosquitto 2.x broker config (`0.0.0.0:1883`, anonymous).
- `scripts/run_pi.sh` — Lab RPi 4 launcher (provisions standalone Python 3.11 via `uv`, installs `.[pi]` dependencies, starts local Mosquitto, prints RPi IP, stops/restores `ip-oled.service`, runs `pi_device`).

## Setup (Windows)

```powershell
uv venv --python 3.13
uv pip install -e ".[pc,pi,dev]"

# Build Web UI (served directly by pc_daemon at http://127.0.0.1:8765)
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
   The script automatically provisions standalone Python 3.11 via `uv` into `.venv` (so system Python 3.9 on RPi OS Bullseye stays untouched), installs `.[pi]` dependencies (`paho-mqtt`, `pydantic`, `Pillow`, `luma.oled`, `RPi.GPIO`, `spidev`, `mfrc522`), starts local Mosquitto (`0.0.0.0:1883`), prints the RPi IP address, and launches `pi_device`.
2. **On Windows:**
   Run `.venv\Scripts\gizmo-pc.exe` (no console window) or `.venv\Scripts\python -m pc_daemon`.
   Double-click the tray icon (**Open Dashboard** → `http://127.0.0.1:8765`), enter the RPi IP in **RPi Broker IP**, and click **Connect** (saved to `gizmo.toml`).

### Local Testing on Windows (`--sim`)

```powershell
mosquitto -c mosquitto_local.conf
.venv\Scripts\gizmo-pc.exe
.venv\Scripts\gizmo-sim.exe
```

OpenAPI interactive docs are available at `http://127.0.0.1:8765/docs`.

## Tests

```powershell
.venv\Scripts\pytest
```

$env:SPOTIPY_CLIENT_ID = "e986b6c3400d4736b18946cd3140a9a4"
$env:SPOTIFY_CARD_UID = "26-FA-26-22-D8"
$env:PLAYLIST_COOL = "spotify:playlist:37i9dQZF1DX0Yxoavh5qJV"
$env:PLAYLIST_WARM = "spotify:playlist:37i9dQZF1DX1gRalH1mWrP"

.\.venv\Scripts\python.exe -m pc_daemon --broker 10.108.33.126

