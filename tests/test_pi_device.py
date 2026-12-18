import threading
from typing import Any, Self

import pytest
from fake_apps import GREEN, RED_LONG
from fake_gizmo import Gizmo
from fake_mqtt import RecordingPublisher
from PIL import Image

from pi_device.climate import Climate, ClimateMonitor
from pi_device.device import CallbackEvent, MqttLinkEvent
from pi_device.environment import EnvironmentPoller
from pi_device.hardware import EnvironmentSensorBackend
from pi_device.hardware.base import OLED_HEIGHT, OLED_WIDTH
from pi_device.hardware.bme280 import Bme280Sensor
from pi_device.input_events import ButtonEvent, EncoderEvent, RfidEvent
from pi_device.spotify.models import SpotifyState, SpotifyStatus
from pi_device.storage import PiDatabase
from pi_device.ui.icons import load_icon
from pi_device.ui.theme import COLOR_GREEN, COLOR_OFFLINE
from shared.mqtt_topics import PcTopics, PiOwner, PiTopics
from shared.profile_protocol import Profile, SaveProfileCmd
from shared.profile_seed import DEFAULT_SEED_PROFILE_ID, WORK_SEED_PROFILE_ID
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
)


@pytest.fixture
def gizmo(pi_database: PiDatabase) -> Gizmo:
    return Gizmo(pi_database)


def _app_state(app_name: str) -> AppStatePayload:
    return AppStatePayload(app_name=app_name, process_name="app.exe", encoder_hint="Tabs")


def _colors(image: Image.Image) -> set[Any]:
    return {image.getpixel((x, y)) for x in range(image.width) for y in range(image.height)}


def test_inputs_reach_the_pc_only_when_it_is_on(gizmo: Gizmo) -> None:
    # A state remembered by the broker outlives the PC program
    gizmo.receive(PcTopics.APP_STATE, _app_state("Chrome"))
    gizmo.use(GREEN, EncoderEvent(delta=-2))
    assert gizmo.publisher.messages == []

    gizmo.turn_on_pc()
    gizmo.use(GREEN, EncoderEvent(delta=-2))
    assert gizmo.publisher.messages == [
        (
            PiTopics.APP_BUTTON,
            ButtonInputPayload(button=ButtonControl.GREEN, gesture=ButtonGesture.SHORT),
        ),
        (PiTopics.APP_ENCODER, EncoderInputPayload(delta=-2)),
    ]

    # Without the broker nothing is known about the PC
    gizmo.device.handle_event(MqttLinkEvent(connected=False))
    gizmo.use(GREEN)
    assert len(gizmo.publisher.messages) == 2


def test_card_switches_the_profile_whatever_is_on_the_screen(gizmo: Gizmo) -> None:
    gizmo.use(RED_LONG, RfidEvent(uid="SIM-WORK"))
    assert gizmo.profile() == "Work"
    (announced,) = gizmo.publisher.sent(PiTopics.PROFILES)
    assert announced.active_id == WORK_SEED_PROFILE_ID

    gizmo.use(RfidEvent(uid="SIM-WORK"), RfidEvent(uid="AA-BB"))
    assert gizmo.device.context.feedback == FeedbackPayload(text="Unknown card", ok=False)
    assert gizmo.profile() == "Work"
    assert gizmo.publisher.sent(PiTopics.PROFILES) == [announced]
    assert gizmo.publisher.sent(PiTopics.RFID) == [
        RfidPayload(uid="SIM-WORK"),
        RfidPayload(uid="SIM-WORK", is_rescan=True),
        RfidPayload(uid="AA-BB"),
    ]


def test_profile_renamed_on_the_pc_is_shown_at_once(gizmo: Gizmo) -> None:
    gizmo.turn_on_pc()
    default = gizmo.tick(at=1.0).tobytes()
    renamed = Profile(id=DEFAULT_SEED_PROFILE_ID, name="Home", rfid_uid="SIM-DEFAULT")
    gizmo.receive(PcTopics.PROFILE_CMD, SaveProfileCmd(profile=renamed))
    assert gizmo.tick(at=2.0).tobytes() != default


def test_pc_learns_the_profiles_when_the_broker_is_back(gizmo: Gizmo) -> None:
    gizmo.device.handle_event(MqttLinkEvent(connected=True))
    (announced,) = gizmo.publisher.sent(PiTopics.PROFILES)
    assert announced.active_id == DEFAULT_SEED_PROFILE_ID
    assert announced.default_id == DEFAULT_SEED_PROFILE_ID


@pytest.mark.parametrize("gesture", list(ButtonGesture))
def test_app_is_chosen_from_the_menu(gizmo: Gizmo, gesture: ButtonGesture) -> None:
    gizmo.device.handle_event(MqttLinkEvent(connected=True))
    # The menu goes round: the app before the first one is the last one
    gizmo.use(RED_LONG, EncoderEvent(delta=-1))
    menu = gizmo.screen()
    gizmo.use(ButtonEvent(ButtonControl.GREEN, gesture))
    assert gizmo.mode() == AppMode.POMODORO
    assert _colors(menu) >= {gizmo.device.active_app.accent}

    gizmo.use(RED_LONG, EncoderEvent(delta=1), ButtonEvent(ButtonControl.RED, gesture))
    assert not gizmo.device.switcher.is_open
    assert gizmo.publisher.sent(PiTopics.MODE) == [
        ModePayload(mode=AppMode.APP),
        ModePayload(mode=AppMode.POMODORO),
    ]

    # It always opens at the current app
    gizmo.use(RED_LONG, EncoderEvent(delta=1), GREEN)
    assert gizmo.mode() == AppMode.APP


def test_spotify_knows_whether_anyone_looks_at_it(gizmo: Gizmo) -> None:
    next_app = (RED_LONG, EncoderEvent(delta=1), GREEN)
    gizmo.use(*next_app, *next_app)
    assert (gizmo.mode(), gizmo.player.is_active) == (AppMode.SPOTIFY, True)
    gizmo.use(*next_app)
    assert not gizmo.player.is_active


def test_playing_music_is_announced_in_every_app(gizmo: Gizmo) -> None:
    silent = gizmo.screen()
    gizmo.spotify.show(SpotifyState(SpotifyStatus.PLAYING), gizmo.device.context)
    playing = gizmo.screen()
    name, badge = (0, 0, 80, 12), (80, 0, OLED_WIDTH, 12)
    assert playing.crop(name).tobytes() == silent.crop(name).tobytes()
    assert playing.crop(badge).tobytes() != silent.crop(badge).tobytes()


def test_error_in_one_event_does_not_freeze_the_device(gizmo: Gizmo) -> None:
    def fail() -> None:
        raise ValueError("unexpected")

    device, reached = gizmo.device, threading.Event()
    device.start()
    device.post(CallbackEvent(fail))
    device.post(CallbackEvent(reached.set))
    assert reached.wait(timeout=5.0)
    device.stop()


def test_feedback_is_shown_for_its_time(gizmo: Gizmo) -> None:
    gizmo.turn_on_pc()
    before = gizmo.tick(at=2.0).tobytes()
    gizmo.receive(PcTopics.FEEDBACK, FeedbackPayload(text="Vol 50%", duration_ms=500))
    assert gizmo.tick(at=2.4).tobytes() != before
    assert gizmo.tick(at=2.6).tobytes() == before


def test_missing_pc_looks_the_same_in_every_app_that_needs_it(pi_database: PiDatabase) -> None:
    bodies: set[bytes] = set()
    for mode in (AppMode.APP, AppMode.HOME, AppMode.POMODORO):
        gizmo = Gizmo(pi_database, mode)
        icon = load_icon(gizmo.device.active_app.status_icon)
        icon_pixel = (2 + next(x for x in range(icon.width) if icon.getpixel((x, 5)) == 255), 6)

        offline = gizmo.screen()
        assert offline.getpixel(icon_pixel) == COLOR_OFFLINE
        bodies.add(offline.crop((0, 13, OLED_WIDTH, OLED_HEIGHT)).tobytes())
        gizmo.turn_on_pc()
        assert gizmo.screen().getpixel(icon_pixel) == COLOR_GREEN
    assert len(bodies) == 1


def test_screen_is_redrawn_only_when_something_moves(pi_database: PiDatabase) -> None:
    def frames_in_two_seconds(app_name: str) -> int:
        gizmo = Gizmo(pi_database)
        gizmo.turn_on_pc()
        gizmo.receive(PcTopics.APP_STATE, _app_state(app_name))
        for step in range(100):
            gizmo.tick(at=10.0 + step * 0.02)
        return len(gizmo.display.frames)

    assert frames_in_two_seconds("Chrome") == 1
    # A long name rests for 1.5 s and then moves at about 20 frames per second
    assert 5 <= frames_in_two_seconds("Microsoft Visual Studio Code Insiders") <= 12


class FakeBme280:
    """Sensor driver together with its bus and the sample it returns."""

    def __init__(self, temperature: float) -> None:
        self.temperature = temperature
        self.pressure = 1013.249
        self.humidity = 48.712
        self.fails = False
        self.calibrations = 0
        self.closes = 0

    def load_calibration_params(self, bus: object, address: int) -> object:
        self.calibrations += 1
        return object()

    def sample(self, bus: object, address: int, compensation_params: object) -> Self:
        if self.fails:
            raise OSError("I2C bus error")
        return self

    def close(self) -> None:
        self.closes += 1


def test_sensor_is_calibrated_again_only_after_an_error() -> None:
    chip = FakeBme280(temperature=21.456)
    sensor = Bme280Sensor(address=0x76, open_bus=lambda: chip, driver=chip)
    expected = EnvironmentPayload(temperature_c=21.46, pressure_hpa=1013.25, humidity_pct=48.71)
    assert [sensor.read(), sensor.read()] == [expected, expected]
    assert (chip.calibrations, chip.closes) == (1, 0)

    chip.fails = True
    with pytest.raises(OSError, match="I2C bus error"):
        sensor.read()
    chip.fails = False
    assert sensor.read() == expected
    assert (chip.calibrations, chip.closes) == (2, 1)


def test_poller_skips_failed_readings() -> None:
    class UnreliableSensor(EnvironmentSensorBackend):
        fails = True

        def read(self) -> EnvironmentPayload:
            if self.fails:
                raise OSError("I2C disconnected")
            return EnvironmentPayload(temperature_c=19.2, pressure_hpa=1004.5, humidity_pct=56.0)

    readings: list[EnvironmentPayload] = []
    sensor = UnreliableSensor()
    poller = EnvironmentPoller(sensor, readings.append, interval_s=30.0)
    poller.poll_once()
    assert readings == []
    sensor.fails = False
    poller.poll_once()
    assert readings == [sensor.read()]


def test_climate_goes_to_the_pc_and_to_the_listener_when_it_changes() -> None:
    publisher = RecordingPublisher[PiOwner]()
    changes: list[Climate] = []
    monitor = ClimateMonitor(publisher, changes.append)
    reading = EnvironmentPayload(temperature_c=19.2, pressure_hpa=1004.5, humidity_pct=56.0)
    monitor.update(reading)
    monitor.update(reading)
    assert [climate.environment for climate in changes] == [reading]
    assert publisher.sent(PiTopics.ENVIRONMENT) == [reading, reading]
    assert len(publisher.sent(PiTopics.MOOD)) == 2
