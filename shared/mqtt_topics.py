from enum import StrEnum


class Topic(StrEnum):
    # RPi -> PC
    IN_RFID = "gizmo/in/rfid"
    IN_INPUT = "gizmo/in/input"
    IN_MODE = "gizmo/in/mode"
    STATUS_PI = "gizmo/status/pi"

    # PC -> RPi
    OUT_APP_STATE = "gizmo/out/app_state"
    OUT_FEEDBACK = "gizmo/out/feedback"
    STATUS_PC = "gizmo/status/pc"
