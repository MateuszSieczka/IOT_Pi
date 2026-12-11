from pathlib import Path


def read_temperature() -> float:
    root = Path("/sys/bus/w1/devices")

    sensor = next(iter(root.glob("28-*/w1_slave")), None)

    if sensor is None:
        raise OSError("DS18B20 not found")

    lines = sensor.read_text().splitlines()

    if len(lines) < 2 or not lines[0].strip().endswith("YES"):
        raise ValueError("Invalid sensor reading")

    _, marker, value = lines[1].partition("t=")

    if not marker:
        raise ValueError("Temperature unavailable")

    return int(value) / 1000
