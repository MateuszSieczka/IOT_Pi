from PIL import Image

from pi_device.apps import create_default_registry
from pi_device.device import GizmoDevice, HardwareInputEvent, MqttInboundEvent, MqttLinkEvent
from pi_device.hardware import DisplayBackend, InputBackend, NullLedBackend
from pi_device.hardware.base import InputCallback
from pi_device.input_events import ButtonEvent, EncoderEvent, RfidEvent
from pi_device.ui import OLED_HEIGHT, OLED_WIDTH
from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import PcToPiTopic, PiToPcTopic
from shared.protocol import (
    AppMode,
    AppStatePayload,
    ControlType,
    FeedbackPayload,
    GestureType,
    InputPayload,
    ModePayload,
    RfidPayload,
)


class FakeDisplay(DisplayBackend):
    def __init__(self) -> None:
        self.frames: list[Image.Image] = []

    def show(self, image: Image.Image) -> None:
        self.frames.append(image)

    def close(self) -> None:
        pass


class FakeInputs(InputBackend):
    def start(self, on_event: InputCallback) -> None:
        pass

    def stop(self) -> None:
        pass


class FakePublisher(MqttPublisher[PiToPcTopic]):
    def __init__(self) -> None:
        self.messages: list[tuple[PiToPcTopic, str, bool]] = []

    def publish(self, topic: PiToPcTopic, payload: str, qos: int = 0, retain: bool = False) -> None:
        self.messages.append((topic, payload, retain))


def test_pi_device_app_control_switcher_and_rendering() -> None:
    display = FakeDisplay()
    pub = FakePublisher()
    device = GizmoDevice(
        registry=create_default_registry(),
        display=display,
        inputs=FakeInputs(),
        leds=NullLedBackend(),
        publisher=pub,
        min_frame_interval_s=0.0,
    )

    device.handle_event(MqttLinkEvent(connected=True), now=1.0)
    device.handle_event(
        MqttInboundEvent(
            PcToPiTopic.APP_STATE,
            AppStatePayload(
                profile="Default",
                app_name="Chrome",
                process_name="chrome.exe",
                green_hint="NewTab",
                red_hint="Close",
                encoder_hint="Tabs",
            ).model_dump_json(),
        ),
        now=1.1,
    )
    device.tick(now=1.2)
    assert len(display.frames) == 1
    assert display.frames[-1].size == (OLED_WIDTH, OLED_HEIGHT)

    # RFID event publishes to gizmo/in/rfid
    device.handle_event(HardwareInputEvent(RfidEvent(uid="SIM-WORK")), now=1.3)
    assert (PiToPcTopic.RFID, RfidPayload(uid="SIM-WORK").model_dump_json(), False) in pub.messages

    # Green short in APP mode publishes input
    device.handle_event(
        HardwareInputEvent(ButtonEvent(ControlType.GREEN, GestureType.SHORT)), now=1.4
    )
    expected_in = InputPayload(
        control=ControlType.GREEN, gesture=GestureType.SHORT
    ).model_dump_json()
    assert (PiToPcTopic.INPUT, expected_in, False) in pub.messages

    # Feedback toast displays and expires cleanly
    device.handle_event(
        MqttInboundEvent(
            PcToPiTopic.FEEDBACK,
            FeedbackPayload(text="Vol 50%", duration_ms=500).model_dump_json(),
        ),
        now=2.0,
    )
    device.tick(now=2.1)
    assert device.context.feedback is not None
    device.tick(now=2.6)
    assert device.context.feedback is None

    # RED long-press opens App Switcher -> rotate CW -> GREEN confirms HOME
    device.handle_event(HardwareInputEvent(ButtonEvent(ControlType.RED, GestureType.LONG)), now=3.0)
    assert device.switcher.is_open is True
    device.tick(now=3.1)

    device.handle_event(HardwareInputEvent(EncoderEvent(delta=1)), now=3.2)
    device.handle_event(
        HardwareInputEvent(ButtonEvent(ControlType.GREEN, GestureType.SHORT)), now=3.3
    )
    assert device.switcher.is_open is False
    assert device.active_app.mode == AppMode.HOME
    assert (
        PiToPcTopic.MODE,
        ModePayload(mode=AppMode.HOME).model_dump_json(),
        True,
    ) in pub.messages

    # Render placeholder app frame
    device.tick(now=3.4)
    assert display.frames[-1].size == (OLED_WIDTH, OLED_HEIGHT)
