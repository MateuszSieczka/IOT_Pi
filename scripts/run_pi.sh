#!/usr/bin/env bash
set -euo pipefail

# Run Gizmo on Raspberry Pi 4 using managed Python 3.11 (via uv),
# automatic dependency setup, local Mosquitto broker (default), and OLED service cleanup.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
VENV_DIR="${REPO_DIR}/.venv"
PYTHON_VERSION="3.11"

export PATH="${HOME}/.local/bin:${HOME}/.cargo/bin:${PATH}"

cd "${REPO_DIR}"

ensure_apt_pkgs() {
    command -v apt-get >/dev/null 2>&1 || return 0
    local missing=()
    local pkg
    for pkg in "$@"; do
        if ! dpkg -s "${pkg}" >/dev/null 2>&1; then
            missing+=("${pkg}")
        fi
    done
    if [ "${#missing[@]}" -gt 0 ]; then
        echo "[Gizmo] Installing missing system packages: ${missing[*]}..."
        sudo apt-get update -qq
        sudo apt-get install -y "${missing[@]}"
    fi
}

ensure_uv() {
    if command -v uv >/dev/null 2>&1; then
        return 0
    fi
    ensure_apt_pkgs curl
    echo "[Gizmo] Installing uv to provision Python ${PYTHON_VERSION}..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    export PATH="${HOME}/.local/bin:${HOME}/.cargo/bin:${PATH}"
    if ! command -v uv >/dev/null 2>&1; then
        echo "[Gizmo] ERROR: uv installed, but not found on PATH." >&2
        exit 1
    fi
}

venv_has_python_311() {
    [ -x "${VENV_DIR}/bin/python" ] && "${VENV_DIR}/bin/python" -c \
        'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null
}

venv_has_deps() {
    "${VENV_DIR}/bin/python" -c '
import importlib.util
for mod in ("paho.mqtt", "pydantic", "httpx", "sqlalchemy", "alembic", "luma.oled", "PIL", "RPi.GPIO", "spidev", "smbus2", "bme280", "mfrc522", "pi_device"):
    if importlib.util.find_spec(mod) is None:
        raise SystemExit(1)
' 2>/dev/null
}

if ! venv_has_python_311; then
    ensure_uv
    if [ -d "${VENV_DIR}" ]; then
        echo "[Gizmo] Removing existing .venv (Python < ${PYTHON_VERSION})..."
        rm -rf "${VENV_DIR}"
    fi
    echo "[Gizmo] Ensuring Python ${PYTHON_VERSION} is available..."
    uv python install "${PYTHON_VERSION}"
    echo "[Gizmo] Creating .venv with Python ${PYTHON_VERSION}..."
    uv venv --python "${PYTHON_VERSION}" "${VENV_DIR}"
fi

if ! venv_has_deps; then
    ensure_uv
    ensure_apt_pkgs build-essential libjpeg-dev zlib1g-dev libfreetype6-dev
    echo "[Gizmo] Installing Raspberry Pi dependencies into .venv..."
    uv pip install --python "${VENV_DIR}/bin/python" -e "${REPO_DIR}[pi]"
fi

# Start local Mosquitto unless caller explicitly specified an external --broker.
USE_LOCAL_BROKER=1
for arg in "$@"; do
    if [ "${arg}" = "--broker" ]; then
        USE_LOCAL_BROKER=0
        break
    fi
done

OLED_WAS_ACTIVE=0
SYS_MOSQ_WAS_ACTIVE=0
LOCAL_MOSQ_PID=""

cleanup() {
    if [ -n "${LOCAL_MOSQ_PID}" ]; then
        kill "${LOCAL_MOSQ_PID}" 2>/dev/null || true
    fi
    if [ "${SYS_MOSQ_WAS_ACTIVE}" -eq 1 ]; then
        sudo systemctl start mosquitto.service || true
    fi
    if [ "${OLED_WAS_ACTIVE}" -eq 1 ]; then
        sudo systemctl start ip-oled.service || true
    fi
}
trap cleanup EXIT INT TERM

wait_for_local_broker() {
    local pid="$1"
    local port="${2:-1883}"
    local attempts=50
    local i
    for ((i = 0; i < attempts; i++)); do
        if ! kill -0 "${pid}" 2>/dev/null; then
            echo "[Gizmo] ERROR: Local Mosquitto exited unexpectedly before becoming ready." >&2
            return 1
        fi
        if (exec 3<>"/dev/tcp/127.0.0.1/${port}") 2>/dev/null; then
            return 0
        fi
        sleep 0.1
    done
    echo "[Gizmo] ERROR: Local Mosquitto did not start listening on 127.0.0.1:${port} in time." >&2
    return 1
}

if [ "${USE_LOCAL_BROKER}" -eq 1 ]; then
    ensure_apt_pkgs mosquitto
    if systemctl is-active --quiet mosquitto.service 2>/dev/null; then
        SYS_MOSQ_WAS_ACTIVE=1
        echo "[Gizmo] Stopping system mosquitto.service..."
        sudo systemctl stop mosquitto.service
    fi
    echo "[Gizmo] Starting local Mosquitto broker..."
    mosquitto -c "${REPO_DIR}/mosquitto_local.conf" &
    LOCAL_MOSQ_PID=$!
    wait_for_local_broker "${LOCAL_MOSQ_PID}" 1883
fi

if systemctl is-active --quiet ip-oled.service 2>/dev/null; then
    OLED_WAS_ACTIVE=1
    echo "[Gizmo] Stopping ip-oled.service..."
    sudo systemctl stop ip-oled.service
fi

PI_IPS="$(hostname -I 2>/dev/null | xargs || true)"
PY_VER="$("${VENV_DIR}/bin/python" --version 2>&1)"
echo "[Gizmo] Using ${PY_VER}"
echo "[Gizmo] Raspberry Pi IP(s): ${PI_IPS:-unknown} (MQTT port 1883)"
echo "[Gizmo] Launching pi_device..."

"${VENV_DIR}/bin/python" -m pi_device "$@"
