from enum import StrEnum


class PiToPcTopic(StrEnum):
    """MQTT topics published by Raspberry Pi and subscribed by PC daemon."""

    RFID = "gizmo/in/rfid"
    INPUT = "gizmo/in/input"
    MODE = "gizmo/in/mode"
    STATUS_PI = "gizmo/status/pi"


class PcToPiTopic(StrEnum):
    """MQTT topics published by PC daemon and subscribed by Raspberry Pi."""

    APP_STATE = "gizmo/out/app_state"
    FEEDBACK = "gizmo/out/feedback"
    STATUS_PC = "gizmo/status/pc"
