#!/usr/bin/env bash
set -euo pipefail

# Run Gizmo on Raspberry Pi 4 with local Mosquitto broker (default) and OLED service cleanup.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
VENV_DIR="${REPO_DIR}/.venv"

cd "${REPO_DIR}"

if [ ! -d "${VENV_DIR}" ]; then
    python3 -m venv --system-site-packages "${VENV_DIR}"
    "${VENV_DIR}/bin/pip" install --quiet --upgrade "paho-mqtt>=2.1.0" "pydantic>=2.9.0" "luma.oled>=3.13.0"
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

if [ "${USE_LOCAL_BROKER}" -eq 1 ]; then
    if systemctl is-active --quiet mosquitto.service 2>/dev/null; then
        SYS_MOSQ_WAS_ACTIVE=1
        sudo systemctl stop mosquitto.service
    fi
    mosquitto -c "${REPO_DIR}/mosquitto_local.conf" &
    LOCAL_MOSQ_PID=$!
    sleep 0.5
fi

if systemctl is-active --quiet ip-oled.service 2>/dev/null; then
    OLED_WAS_ACTIVE=1
    sudo systemctl stop ip-oled.service
fi

PI_IPS="$(hostname -I 2>/dev/null | xargs || true)"
echo "[Gizmo] Raspberry Pi IP(s): ${PI_IPS:-unknown} (MQTT port 1883)"

"${VENV_DIR}/bin/python" -m pi_device "$@"
