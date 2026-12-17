from dataclasses import dataclass
from typing import Any

import pytest
from PIL import Image, ImageDraw
from pydantic import BaseModel

from pi_device.apps import create_default_registry
from pi_device.device import CallbackEvent, GizmoDevice, HardwareInputEvent, MqttLinkEvent
from pi_device.environment import EnvironmentPoller
from pi_device.hardware import (
    CompositeEnvironmentSensor,
    DisplayBackend,
    EnvironmentReading,
    EnvironmentSensorBackend,
    InputBackend,
    NullLedBackend,
)
from pi_device.hardware.base import InputCallback
from pi_device.input_events import ButtonEvent, EncoderEvent, RfidEvent
from pi_device.ui import OLED_HEIGHT, OLED_WIDTH
from pi_device.ui.fonts import FontFamily, load_font
from shared.mqtt_client import MqttPublisher, MqttRouter
from shared.mqtt_topics import PayloadT, PcTopics, PiOwner, PiTopics, TopicSpec
from shared.protocol import (
    AppMode,
    AppStatePayload,
    ButtonControl,
    ButtonGesture,
    ButtonInputPayload,
    DeviceStatus,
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
    StatusPayload,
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


@dataclass(frozen=True)
class FakeBme280Sample:
    temperature: float
    pressure: float
    humidity: float


class FakeBme280Bus:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


class FakeBme280Driver:
    def __init__(self, sample: FakeBme280Sample | Exception) -> None:
        self.sample_result = sample
        self.calibration_calls: list[int] = []
        self.sample_calls: list[int] = []

    def load_calibration_params(self, bus: Any, address: int) -> object:
        self.calibration_calls.append(address)
        return object()

    def sample(self, bus: Any, address: int, compensation_params: Any) -> FakeBme280Sample:
        self.sample_calls.append(address)
        if isinstance(self.sample_result, Exception):
            raise self.sample_result
        return self.sample_result


def test_bme280_sensor_reads_temperature_pressure_and_humidity() -> None:
    from pi_device.hardware.bme280 import Bme280Sensor

    driver = FakeBme280Driver(FakeBme280Sample(temperature=21.456, pressure=1013.249, humidity=48.712))
    sensor = Bme280Sensor(address=0x76, i2c=FakeBme280Bus(), driver=driver)

    reading = sensor.read()
    assert reading == EnvironmentReading(temperature_c=21.46, pressure_hpa=1013.25, humidity_pct=48.71)
    assert sensor.get_temperature() == pytest.approx(21.46)
    assert sensor.get_pressure() == pytest.approx(1013.25)
    assert sensor.get_humidity() == pytest.approx(48.71)
    # Calibration is loaded once and reused across subsequent reads.
    assert driver.calibration_calls == [0x76]
    assert driver.sample_calls == [0x76, 0x76, 0x76, 0x76]


def test_bme280_sensor_resets_calibration_on_io_error_and_validates_range() -> None:
    from pi_device.hardware.bme280 import Bme280Sensor

    driver = FakeBme280Driver(OSError("I2C bus error"))
    sensor = Bme280Sensor(address=0x76, i2c=FakeBme280Bus(), driver=driver)
    with pytest.raises(OSError, match="I2C bus error"):
        sensor.read()

    # Recovery after transient I/O error reloads calibration cleanly.
    driver.sample_result = FakeBme280Sample(temperature=20.0, pressure=1010.0, humidity=50.0)
    assert sensor.read() == EnvironmentReading(temperature_c=20.0, pressure_hpa=1010.0, humidity_pct=50.0)
    assert driver.calibration_calls == [0x76, 0x76]

    out_of_range = Bme280Sensor(
        i2c=FakeBme280Bus(),
        driver=FakeBme280Driver(FakeBme280Sample(temperature=150.0, pressure=1010.0, humidity=50.0)),
    )
    with pytest.raises(ValueError, match="out of range"):
        out_of_range.read()


def test_composite_environment_sensor_combines_sensors_and_deduplicates_close() -> None:
    from pi_device.hardware.bme280 import Bme280Sensor

    class ExternalTempProbe:
        def __init__(self) -> None:
            self.close_count = 0

        def get_temperature(self) -> float:
            return 19.75

        def close(self) -> None:
            self.close_count += 1

    class CountingBme280(Bme280Sensor):
        def __init__(self) -> None:
            super().__init__(
                i2c=FakeBme280Bus(),
                driver=FakeBme280Driver(
                    FakeBme280Sample(temperature=22.0, pressure=1008.5, humidity=61.2)
                ),
            )
            self.close_count = 0

        def close(self) -> None:
            self.close_count += 1
            super().close()

    probe = ExternalTempProbe()
    bme = CountingBme280()
    composite = CompositeEnvironmentSensor(temperature=probe, pressure=bme, humidity=bme)

    assert composite.read() == EnvironmentReading(
        temperature_c=19.75,
        pressure_hpa=1008.5,
        humidity_pct=61.2,
    )
    composite.close()
    assert probe.close_count == 1
    assert bme.close_count == 1


def test_environment_poller_publishes_readings_and_handles_sensor_errors() -> None:
    class FailingSensor(EnvironmentSensorBackend):
        def get_temperature(self) -> float:
            raise OSError("I2C disconnected")

        def get_pressure(self) -> float:
            raise OSError("I2C disconnected")

        def get_humidity(self) -> float:
            raise OSError("I2C disconnected")

        def read(self) -> EnvironmentReading:
            raise OSError("I2C disconnected")

    class FixedSensor(EnvironmentSensorBackend):
        def get_temperature(self) -> float:
            return 19.2

        def get_pressure(self) -> float:
            return 1004.5

        def get_humidity(self) -> float:
            return 56.0

        def read(self) -> EnvironmentReading:
            return EnvironmentReading(
                temperature_c=self.get_temperature(),
                pressure_hpa=self.get_pressure(),
                humidity_pct=self.get_humidity(),
            )

    pub = FakePublisher()
    assert EnvironmentPoller(FailingSensor(), pub).poll_once() is None
    assert pub.messages == []

    reading = EnvironmentPoller(FixedSensor(), pub).poll_once()
    assert reading == EnvironmentReading(temperature_c=19.2, pressure_hpa=1004.5, humidity_pct=56.0)
    assert pub.messages == [
        (
            PiTopics.ENVIRONMENT,
            EnvironmentPayload(temperature_c=19.2, pressure_hpa=1004.5, humidity_pct=56.0),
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

    # Retained app payloads outlive the PC daemon, so only gizmo/status/pc marks it online
    deliver(
        PcTopics.APP_STATE.name,
        AppStatePayload(
            profile="Default", app_name="Chrome", process_name="chrome.exe"
        ).model_dump_json(),
        now=0.1,
    )
    deliver(
        PcTopics.SPOTIFY_STATE.name,
        SpotifyStatePayload(status=SpotifyStatus.PLAYING).model_dump_json(),
        now=0.2,
    )
    assert device.context.pc_online is False
    deliver(
        PcTopics.STATUS.name,
        StatusPayload(status=DeviceStatus.ONLINE).model_dump_json(),
        now=0.3,
    )
    assert device.context.pc_online is True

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


@pytest.mark.parametrize("family", list(FontFamily))
def test_bundled_fonts_render_polish_and_accented_letters(family: FontFamily) -> None:
    font = load_font(11, family)

    def glyph(char: str) -> bytes:
        image = Image.new("L", (24, 24))
        ImageDraw.Draw(image).text((2, 2), char, font=font, fill=255)
        return image.tobytes()

    missing = glyph("\U0010fffe")
    assert [c for c in "ąćęłńóśźżĄĆĘŁŃÓŚŹŻéüñö—’°" if glyph(c) == missing] == []
