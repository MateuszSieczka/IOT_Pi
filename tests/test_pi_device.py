from dataclasses import dataclass
from typing import Any, Final

import pytest
from fake_apps import create_test_registry
from PIL import Image, ImageDraw
from PIL.ImageFont import FreeTypeFont
from pydantic import BaseModel

from pi_device.apps import SpotifyApp
from pi_device.climate import Climate, ClimateMonitor
from pi_device.color import RgbColor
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
from pi_device.hardware.base import OLED_HEIGHT, OLED_WIDTH, InputCallback
from pi_device.input_events import ButtonEvent, EncoderEvent, RfidEvent
from pi_device.shell import AppSwitcher, SwitcherAction
from pi_device.shell.renderer import FONT_BADGE
from pi_device.spotify.models import SpotifyState, SpotifyStatus
from pi_device.ui.fonts import FontFamily, load_font
from pi_device.ui.icons import load_icon
from pi_device.ui.theme import COLOR_GREEN, COLOR_OFFLINE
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
    StatusPayload,
)

ONLINE: Final[StatusPayload] = StatusPayload(status=DeviceStatus.ONLINE)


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


def show_spotify(device: GizmoDevice, state: SpotifyState) -> None:
    assert isinstance(device.active_app, SpotifyApp)
    device.active_app.show(state, device.context)


def test_pi_device_app_control_switcher_and_rendering() -> None:
    display = FakeDisplay()
    pub = FakePublisher()
    device = GizmoDevice(
        registry=create_test_registry(),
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
        PcTopics.FEEDBACK,
        PcTopics.STATUS,
    }
    device.handle_event(MqttLinkEvent(connected=True), now=1.0)
    deliver(PcTopics.STATUS.name, ONLINE.model_dump_json(), now=1.05)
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
    switcher = AppSwitcher(create_test_registry().all())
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


def test_environment_poller_reports_readings_and_skips_sensor_errors() -> None:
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

    readings: list[EnvironmentPayload] = []
    EnvironmentPoller(FailingSensor(), readings.append).poll_once()
    assert readings == []
    EnvironmentPoller(FixedSensor(), readings.append).poll_once()
    assert readings == [
        EnvironmentPayload(temperature_c=19.2, pressure_hpa=1004.5, humidity_pct=56.0)
    ]


def test_climate_goes_to_the_pc_and_to_the_listener_when_it_changes() -> None:
    publisher = FakePublisher()
    changes: list[Climate] = []
    monitor = ClimateMonitor(publisher, changes.append)
    reading = EnvironmentPayload(temperature_c=19.2, pressure_hpa=1004.5, humidity_pct=56.0)
    monitor.update(reading)
    monitor.update(reading)
    assert [climate.environment for climate in changes] == [reading]
    assert [topic for topic, _payload in publisher.messages] == [
        PiTopics.ENVIRONMENT,
        PiTopics.MOOD,
    ] * 2


def test_only_status_topic_marks_pc_online() -> None:
    device = GizmoDevice(
        registry=create_test_registry(),
        display=FakeDisplay(),
        inputs=FakeInputs(),
        leds=NullLedBackend(),
        publisher=FakePublisher(),
    )
    router = MqttRouter(device.routes())

    # Retained app payloads outlive the PC daemon
    app_state = AppStatePayload(profile="Default", app_name="Chrome", process_name="chrome.exe")
    router.dispatch(PcTopics.APP_STATE.name, app_state.model_dump_json())
    assert device.context.pc_online is False

    router.dispatch(PcTopics.STATUS.name, ONLINE.model_dump_json())
    assert device.context.pc_online is True


@pytest.mark.parametrize("mqtt_connected", [False, True])
def test_missing_pc_looks_the_same_in_every_app_that_needs_it(mqtt_connected: bool) -> None:
    bodies: set[bytes] = set()
    for mode in (AppMode.APP, AppMode.HOME, AppMode.POMODORO):
        display = FakeDisplay()
        device = GizmoDevice(
            registry=create_test_registry(),
            display=display,
            inputs=FakeInputs(),
            leds=NullLedBackend(),
            publisher=FakePublisher(),
            initial_mode=mode,
        )
        icon = load_icon(device.active_app.status_icon)
        solid = next(x for x in range(icon.width) if icon.getpixel((x, 5)) == 255)

        device.handle_event(MqttLinkEvent(connected=mqtt_connected), now=1.0)
        device.render_now(now=1.0)
        assert display.frames[-1].getpixel((2 + solid, 6)) == COLOR_OFFLINE
        bodies.add(display.frames[-1].crop((0, 13, OLED_WIDTH, OLED_HEIGHT)).tobytes())

        device.context.pc_online = True
        device.render_now(now=2.0)
        assert display.frames[-1].getpixel((2 + solid, 6)) == COLOR_GREEN
    assert len(bodies) == 1


@pytest.mark.parametrize(
    ("device_name", "moves"), [("Desktop PC", False), ("Głośnik w salonie na piętrze", True)]
)
def test_long_text_in_status_bar_scrolls(device_name: str, moves: bool) -> None:
    display = FakeDisplay()
    device = GizmoDevice(
        registry=create_test_registry(),
        display=display,
        inputs=FakeInputs(),
        leds=NullLedBackend(),
        publisher=FakePublisher(),
        initial_mode=AppMode.SPOTIFY,
    )
    show_spotify(device, SpotifyState(SpotifyStatus.PLAYING, device_name=device_name))

    for tick in range(100):  # 2 s in 20 ms steps
        device.tick(now=10.0 + tick * 0.02)
    texts = {frame.crop((15, 0, 80, 12)).tobytes() for frame in display.frames}
    icons = {frame.crop((0, 0, 15, 12)).tobytes() for frame in display.frames}
    assert (len(texts) > 4) is moves
    assert len(icons) == 1


@pytest.mark.parametrize(
    ("status", "color"),
    [
        (SpotifyStatus.CONNECTING, COLOR_OFFLINE),
        (SpotifyStatus.OFFLINE, COLOR_OFFLINE),
        (SpotifyStatus.UNLINKED, COLOR_OFFLINE),
        (SpotifyStatus.NO_DEVICES, COLOR_GREEN),
        (SpotifyStatus.PLAYING, COLOR_GREEN),
    ],
)
def test_spotify_icon_shows_connection_to_spotify_not_to_the_pc(
    status: SpotifyStatus, color: RgbColor
) -> None:
    display = FakeDisplay()
    device = GizmoDevice(
        registry=create_test_registry(),
        display=display,
        inputs=FakeInputs(),
        leds=NullLedBackend(),
        publisher=FakePublisher(),
        initial_mode=AppMode.SPOTIFY,
    )
    show_spotify(device, SpotifyState(status))
    device.render_now(now=1.0)
    assert display.frames[-1].getpixel((2, 6)) == color


def test_app_menu_opens_from_the_action_menu() -> None:
    device = GizmoDevice(
        registry=create_test_registry(),
        display=FakeDisplay(),
        inputs=FakeInputs(),
        leds=NullLedBackend(),
        publisher=FakePublisher(),
        initial_mode=AppMode.SPOTIFY,
    )
    device.context.pc_online = True
    for event in (
        ButtonEvent(ButtonControl.GREEN, ButtonGesture.LONG),
        EncoderEvent(delta=9),
        ButtonEvent(ButtonControl.GREEN, ButtonGesture.SHORT),
    ):
        device.handle_event(HardwareInputEvent(event), now=1.0)
    assert device.switcher.is_open
    assert device.switcher.selected_mode == AppMode.SPOTIFY


def test_app_that_needs_pc_gets_no_input_while_offline() -> None:
    publisher = FakePublisher()
    device = GizmoDevice(
        registry=create_test_registry(),
        display=FakeDisplay(),
        inputs=FakeInputs(),
        leds=NullLedBackend(),
        publisher=publisher,
    )
    press = HardwareInputEvent(ButtonEvent(ButtonControl.GREEN, ButtonGesture.SHORT))
    device.handle_event(press, now=1.0)
    assert publisher.messages == []

    device.context.pc_online = True
    device.handle_event(press, now=2.0)
    assert [topic for topic, _payload in publisher.messages] == [PiTopics.APP_BUTTON]


@pytest.mark.parametrize(
    ("app_name", "moves"),
    [("Chrome", False), ("Microsoft Visual Studio Code Insiders", True)],
)
def test_long_app_name_scrolls_and_still_screen_is_not_redrawn(app_name: str, moves: bool) -> None:
    display = FakeDisplay()
    device = GizmoDevice(
        registry=create_test_registry(),
        display=display,
        inputs=FakeInputs(),
        leds=NullLedBackend(),
        publisher=FakePublisher(),
    )
    router = MqttRouter(device.routes())
    router.dispatch(PcTopics.STATUS.name, ONLINE.model_dump_json())
    state = AppStatePayload(profile="Default", app_name=app_name, process_name="app.exe")
    router.dispatch(PcTopics.APP_STATE.name, state.model_dump_json())

    for tick in range(100):  # 2 s in 20 ms steps
        device.tick(now=10.0 + tick * 0.02)
    distinct = {frame.tobytes() for frame in display.frames}
    if not moves:
        assert len(display.frames) == 1
        return
    # One frame before the pause, then about 20 FPS of movement
    assert 5 <= len(display.frames) <= 12
    assert len(distinct) > 4


def _missing_glyphs(chars: str, font: FreeTypeFont) -> list[str]:
    def draw(char: str) -> bytes:
        image = Image.new("L", (24, 24))
        ImageDraw.Draw(image).text((2, 2), char, font=font, fill=255)
        return image.tobytes()

    placeholder = draw("\U0010fffe")
    return [char for char in chars if draw(char) == placeholder]


@pytest.mark.parametrize("family", list(FontFamily))
def test_bundled_fonts_render_polish_and_accented_letters(family: FontFamily) -> None:
    assert _missing_glyphs("ąćęłńóśźżĄĆĘŁŃÓŚŹŻéüñö—’°", load_font(11, family)) == []


def test_badge_font_contains_playing_symbol() -> None:
    assert _missing_glyphs("♪", FONT_BADGE) == []
