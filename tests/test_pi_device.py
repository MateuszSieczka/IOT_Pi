from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from pydantic import BaseModel

from pi_device.apps import create_default_registry
from pi_device.device import CallbackEvent, GizmoDevice, HardwareInputEvent, MqttLinkEvent
from pi_device.environment import EnvironmentPoller
from pi_device.hardware import (
    DisplayBackend,
    EnvironmentReading,
    EnvironmentSensorBackend,
    InputBackend,
    NullEnvironmentSensor,
    NullLedBackend,
)
from pi_device.hardware.base import InputCallback
from pi_device.input_events import ButtonEvent, EncoderEvent, RfidEvent
from pi_device.ui import OLED_HEIGHT, OLED_WIDTH
from shared.mqtt_client import MqttPublisher, MqttRouter
from shared.mqtt_topics import PayloadT, PcTopics, PiOwner, PiTopics, TopicSpec
from shared.protocol import (
    AppMode,
    AppStatePayload,
    ButtonControl,
    ButtonGesture,
    ButtonInputPayload,
    EncoderInputPayload,
    EnvironmentPayload,
    FeedbackPayload,
    ModePayload,
    RfidPayload,
    SpotifyMood,
    SpotifyOpenPcAppCmd,
    SpotifyPlayPauseCmd,
    SpotifyRequestLoginCmd,
    SpotifyStatePayload,
    SpotifyStatus,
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


class FakePublisher(MqttPublisher[PiOwner]):
    def __init__(self) -> None:
        self.messages: list[tuple[TopicSpec[PiOwner, Any], BaseModel]] = []

    def publish(self, topic: TopicSpec[PiOwner, PayloadT], payload: PayloadT) -> None:
        self.messages.append((topic, payload))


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
    router = MqttRouter(device.routes())

    def deliver(topic: str, payload: str, now: float) -> None:
        device.handle_event(
            CallbackEvent(lambda: router.dispatch(topic, payload)),
            now=now,
        )

    assert set(router.topics) == {
        PcTopics.APP_STATE,
        PcTopics.SPOTIFY_STATE,
        PcTopics.SPOTIFY_PLAYLISTS,
        PcTopics.SPOTIFY_DEVICES,
        PcTopics.FEEDBACK,
        PcTopics.STATUS,
    }
    device.handle_event(MqttLinkEvent(connected=True), now=1.0)
    deliver(
        PcTopics.APP_STATE.name,
        AppStatePayload(
            profile="Default",
            app_name="Chrome",
            process_name="chrome.exe",
            green_hint="NewTab",
            red_hint="Close",
            encoder_hint="Tabs",
        ).model_dump_json(),
        now=1.1,
    )
    device.tick(now=1.2)
    assert len(display.frames) == 1
    assert display.frames[-1].size == (OLED_WIDTH, OLED_HEIGHT)

    # RFID event publishes to gizmo/in/rfid
    device.handle_event(HardwareInputEvent(RfidEvent(uid="SIM-WORK")), now=1.3)
    assert (PiTopics.RFID, RfidPayload(uid="SIM-WORK")) in pub.messages

    # Green short and encoder rotate in APP mode publish to separate typed topics
    device.handle_event(
        HardwareInputEvent(ButtonEvent(ButtonControl.GREEN, ButtonGesture.SHORT)), now=1.4
    )
    assert (
        PiTopics.APP_BUTTON,
        ButtonInputPayload(button=ButtonControl.GREEN, gesture=ButtonGesture.SHORT),
    ) in pub.messages

    device.handle_event(HardwareInputEvent(EncoderEvent(delta=-2)), now=1.5)
    assert (PiTopics.APP_ENCODER, EncoderInputPayload(delta=-2)) in pub.messages

    # Feedback toast displays and expires cleanly
    deliver(
        PcTopics.FEEDBACK.name,
        FeedbackPayload(text="Vol 50%", duration_ms=500).model_dump_json(),
        now=2.0,
    )
    device.tick(now=2.1)
    assert device.context.feedback is not None
    device.tick(now=2.6)
    assert device.context.feedback is None

    # RED long-press opens App Switcher -> rotate CW -> GREEN confirms HOME
    device.handle_event(
        HardwareInputEvent(ButtonEvent(ButtonControl.RED, ButtonGesture.LONG)), now=3.0
    )
    assert device.switcher.is_open is True
    device.tick(now=3.1)

    device.handle_event(HardwareInputEvent(EncoderEvent(delta=1)), now=3.2)
    device.handle_event(
        HardwareInputEvent(ButtonEvent(ButtonControl.GREEN, ButtonGesture.SHORT)), now=3.3
    )
    assert device.switcher.is_open is False
    assert device.active_app.mode == AppMode.HOME
    assert (PiTopics.MODE, ModePayload(mode=AppMode.HOME)) in pub.messages

    # Render placeholder app frame
    device.tick(now=3.4)
    assert display.frames[-1].size == (OLED_WIDTH, OLED_HEIGHT)


def test_switcher_accepts_any_green_or_red_gesture() -> None:
    from pi_device.ui import AppSwitcher, SwitcherAction

    switcher = AppSwitcher(create_default_registry().all())
    for gesture in (ButtonGesture.SHORT, ButtonGesture.DOUBLE, ButtonGesture.LONG):
        switcher.open(AppMode.APP)
        assert switcher.handle_input(ButtonEvent(ButtonControl.GREEN, gesture)) == (
            SwitcherAction.SELECT
        )
        assert switcher.is_open is False

        switcher.open(AppMode.APP)
        assert switcher.handle_input(ButtonEvent(ButtonControl.RED, gesture)) == (
            SwitcherAction.CANCEL
        )
        assert switcher.is_open is False


def test_ds18b20_sensor_reads_valid_sysfs_file(tmp_path: Path) -> None:
    from pi_device.hardware.temperature import Ds18b20Sensor, read_ds18b20_temperature

    device_dir = tmp_path / "28-00000abcdef1"
    device_dir.mkdir()
    (device_dir / "w1_slave").write_text(
        "5c 01 4b 46 7f ff 0c 10 1c : crc=1c YES\n5c 01 4b 46 7f ff 0c 10 1c t=21750\n",
        encoding="utf-8",
    )

    assert read_ds18b20_temperature(tmp_path) == pytest.approx(21.75)
    reading = Ds18b20Sensor(tmp_path).read()
    assert reading.temperature_c == pytest.approx(21.75)
    assert reading.pressure_hpa is None


def test_ds18b20_sensor_handles_missing_or_invalid_crc(tmp_path: Path) -> None:
    from pi_device.hardware.temperature import Ds18b20Sensor, read_ds18b20_temperature

    assert Ds18b20Sensor(tmp_path).read().temperature_c is None
    with pytest.raises(OSError):
        read_ds18b20_temperature(tmp_path)

    device_dir = tmp_path / "28-00000abcdef2"
    device_dir.mkdir()
    (device_dir / "w1_slave").write_text(
        "00 00 00 00 00 00 00 00 00 : crc=00 NO\n00 00 00 00 00 00 00 00 00 t=21750\n",
        encoding="utf-8",
    )
    assert Ds18b20Sensor(tmp_path).read().temperature_c is None
    with pytest.raises(ValueError):
        read_ds18b20_temperature(tmp_path)


def test_environment_poller_publishes_readings_and_skips_empty() -> None:
    class FixedSensor(EnvironmentSensorBackend):
        def read(self) -> EnvironmentReading:
            return EnvironmentReading(temperature_c=19.2, pressure_hpa=1004.5)

    pub = FakePublisher()
    assert EnvironmentPoller(NullEnvironmentSensor(), pub).poll_once() is None
    assert pub.messages == []

    reading = EnvironmentPoller(FixedSensor(), pub).poll_once()
    assert reading == EnvironmentReading(temperature_c=19.2, pressure_hpa=1004.5)
    assert pub.messages == [
        (
            PiTopics.ENVIRONMENT,
            EnvironmentPayload(temperature_c=19.2, pressure_hpa=1004.5),
        )
    ]


def test_spotify_app_skeleton_routes_commands_and_rendering() -> None:
    display = FakeDisplay()
    pub = FakePublisher()
    device = GizmoDevice(
        registry=create_default_registry(),
        display=display,
        inputs=FakeInputs(),
        leds=NullLedBackend(),
        publisher=pub,
        initial_mode=AppMode.SPOTIFY,
        min_frame_interval_s=0.0,
    )
    router = MqttRouter(device.routes())

    def deliver(topic: str, payload: str, now: float) -> None:
        device.handle_event(
            CallbackEvent(lambda: router.dispatch(topic, payload)),
            now=now,
        )

    # Unlinked state: GREEN short requests login on PC
    deliver(
        PcTopics.SPOTIFY_STATE.name,
        SpotifyStatePayload(status=SpotifyStatus.UNLINKED).model_dump_json(),
        now=1.0,
    )
    device.handle_event(
        HardwareInputEvent(ButtonEvent(ButtonControl.GREEN, ButtonGesture.SHORT)), now=1.1
    )
    assert (PiTopics.SPOTIFY_CMD, SpotifyRequestLoginCmd()) in pub.messages

    # No devices state: GREEN short requests opening Spotify on PC
    deliver(
        PcTopics.SPOTIFY_STATE.name,
        SpotifyStatePayload(status=SpotifyStatus.NO_DEVICES).model_dump_json(),
        now=1.15,
    )
    device.handle_event(
        HardwareInputEvent(ButtonEvent(ButtonControl.GREEN, ButtonGesture.SHORT)), now=1.18
    )
    assert (PiTopics.SPOTIFY_CMD, SpotifyOpenPcAppCmd()) in pub.messages

    # Playing state: renders body + badge and sends SpotifyPlayPauseCmd
    deliver(
        PcTopics.SPOTIFY_STATE.name,
        SpotifyStatePayload(
            status=SpotifyStatus.PLAYING,
            artist_name="Bonobo",
            track_name="Cirrus",
            volume_percent=60,
            mood=SpotifyMood.CHILL,
            temperature_c=20.0,
        ).model_dump_json(),
        now=1.2,
    )
    device.tick(now=1.3)
    assert display.frames[-1].size == (OLED_WIDTH, OLED_HEIGHT)
    assert device.active_app.get_status_badge(device.context) is not None

    device.handle_event(
        HardwareInputEvent(ButtonEvent(ButtonControl.GREEN, ButtonGesture.SHORT)), now=1.4
    )
    assert (PiTopics.SPOTIFY_CMD, SpotifyPlayPauseCmd()) in pub.messages
