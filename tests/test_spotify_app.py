from typing import Final

import pytest
from pydantic import BaseModel

from pi_device.apps.base import AppContext, Hints
from pi_device.apps.spotify import SpotifyApp
from pi_device.apps.spotify.view import ViewId
from pi_device.input_events import ButtonEvent, EncoderEvent, InputEvent
from pi_device.ui.layout import Column, Element, ListBox, Overflow, Text
from shared.mqtt_client import MqttPublisher, MqttRouter
from shared.mqtt_topics import PayloadT, PcOwner, PcTopics, PiOwner, PiTopics, TopicSpec
from shared.protocol import (
    ButtonControl,
    ButtonGesture,
    SpotifyCancelPendingCmd,
    SpotifyCommand,
    SpotifyDeviceItem,
    SpotifyDevicesPayload,
    SpotifyMood,
    SpotifyNextCmd,
    SpotifyOpenPcAppCmd,
    SpotifyPlaylistItem,
    SpotifyPlaylistSource,
    SpotifyPlaylistsPayload,
    SpotifyPlayPauseCmd,
    SpotifyPlayPlaylistCmd,
    SpotifyPreviousCmd,
    SpotifyRefreshCmd,
    SpotifyRequestLoginCmd,
    SpotifySelectDeviceCmd,
    SpotifyStatePayload,
    SpotifyStatus,
    SpotifyVolumeDeltaCmd,
)

GREEN: Final[ButtonEvent] = ButtonEvent(ButtonControl.GREEN, ButtonGesture.SHORT)
GREEN_DOUBLE: Final[ButtonEvent] = ButtonEvent(ButtonControl.GREEN, ButtonGesture.DOUBLE)
GREEN_LONG: Final[ButtonEvent] = ButtonEvent(ButtonControl.GREEN, ButtonGesture.LONG)
RED: Final[ButtonEvent] = ButtonEvent(ButtonControl.RED, ButtonGesture.SHORT)
RED_DOUBLE: Final[ButtonEvent] = ButtonEvent(ButtonControl.RED, ButtonGesture.DOUBLE)

PLAYING: Final[SpotifyStatePayload] = SpotifyStatePayload(
    status=SpotifyStatus.PLAYING,
    track_name="Nie ma fal",
    artist_name="Dawid Podsiadło",
    volume_percent=60,
    device_name="Desktop PC",
    mood=SpotifyMood.CHILL,
    temperature_c=21.0,
)
CHOOSE_DEVICE: Final[SpotifyStatePayload] = SpotifyStatePayload(status=SpotifyStatus.CHOOSE_DEVICE)
PLAYLISTS: Final[SpotifyPlaylistsPayload] = SpotifyPlaylistsPayload(
    mood=SpotifyMood.CHILL,
    items=(
        SpotifyPlaylistItem(uri="u:1", name="Evening", source=SpotifyPlaylistSource.LEARNED),
        SpotifyPlaylistItem(uri="u:2", name="Downtempo", source=SpotifyPlaylistSource.DISCOVERED),
        SpotifyPlaylistItem(uri="u:3", name="Ulubione", source=SpotifyPlaylistSource.USER),
    ),
)
DEVICES: Final[SpotifyDevicesPayload] = SpotifyDevicesPayload(
    items=(
        SpotifyDeviceItem(id="phone", name="Phone"),
        SpotifyDeviceItem(id="pc", name="Desktop PC", is_active=True),
    )
)


class CommandRecorder(MqttPublisher[PiOwner]):
    def __init__(self) -> None:
        self.commands: list[BaseModel] = []

    def publish(self, topic: TopicSpec[PiOwner, PayloadT], payload: PayloadT) -> None:
        assert topic == PiTopics.SPOTIFY_CMD
        self.commands.append(payload)


def _texts(element: Element) -> list[str]:
    match element:
        case Text(content=content):
            return [content]
        case Column(children=children):
            return [text for child in children for text in _texts(child)]
        case ListBox(title=title, rows=rows, selected_index=index):
            return [title, f"{index + 1}/{len(rows)}", *(row.text for row in rows)]
        case _:
            raise AssertionError(f"Unexpected element: {element}")


class SpotifyHarness:
    """Runs SpotifyApp against real MQTT routes, without a device or broker."""

    def __init__(self) -> None:
        self.app = SpotifyApp()
        self._publisher = CommandRecorder()
        self.ctx = AppContext(publisher=self._publisher, request_redraw=lambda: None)
        self.ctx.pc_online = True
        self._router = MqttRouter(self.app.routes(self.ctx))

    def receive(self, topic: TopicSpec[PcOwner, PayloadT], payload: PayloadT) -> None:
        assert self._router.dispatch(topic.name, payload.model_dump_json())

    def receive_state(self, state: SpotifyStatePayload) -> None:
        self.receive(PcTopics.SPOTIFY_STATE, state)

    def send(self, *events: InputEvent) -> list[BaseModel]:
        """Deliver input events and return the commands they caused."""
        self._publisher.commands.clear()
        for event in events:
            self.app.on_input(event, self.ctx)
        return self.take_commands()

    def take_commands(self) -> list[BaseModel]:
        commands = list(self._publisher.commands)
        self._publisher.commands.clear()
        return commands

    def view(self) -> ViewId:
        return self.app.current_view

    @property
    def texts(self) -> list[str]:
        return _texts(self.app.compose(self.ctx))

    @property
    def hints(self) -> Hints:
        return self.app.get_hints(self.ctx)


@pytest.fixture
def spotify() -> SpotifyHarness:
    harness = SpotifyHarness()
    harness.receive(PcTopics.SPOTIFY_PLAYLISTS, PLAYLISTS)
    harness.receive(PcTopics.SPOTIFY_DEVICES, DEVICES)
    harness.receive_state(PLAYING)
    return harness


def test_now_playing_shows_track_volume_mood_and_device(spotify: SpotifyHarness) -> None:
    assert spotify.texts == ["Dawid Podsiadło", "Nie ma fal", "60% Chill Desktop PC"]
    assert spotify.hints == Hints(green="Pause", red="Lists")
    badge = spotify.app.get_status_badge(spotify.ctx)
    assert badge is not None and badge.text == "♪"

    spotify.receive_state(PLAYING.model_copy(update={"status": SpotifyStatus.PAUSED}))
    assert spotify.hints.green == "Play"
    assert spotify.app.get_status_badge(spotify.ctx) is None


def test_idle_player_shows_surroundings(spotify: SpotifyHarness) -> None:
    spotify.receive_state(
        SpotifyStatePayload(
            status=SpotifyStatus.IDLE, mood=SpotifyMood.COZY, temperature_c=17.6
        )
    )
    assert spotify.texts == ["Spotify", "Nothing playing", "Cozy 18°C"]


@pytest.mark.parametrize(
    ("event", "command"),
    [
        (GREEN, SpotifyPlayPauseCmd()),
        (GREEN_DOUBLE, SpotifyNextCmd()),
        (RED_DOUBLE, SpotifyPreviousCmd()),
        (EncoderEvent(delta=-2), SpotifyVolumeDeltaCmd(delta=-2)),
    ],
)
def test_now_playing_controls(
    spotify: SpotifyHarness, event: InputEvent, command: SpotifyCommand
) -> None:
    assert spotify.send(event) == [command]
    assert spotify.view() == ViewId.NOW_PLAYING


def test_volume_is_previewed_until_pc_answers(spotify: SpotifyHarness) -> None:
    spotify.send(EncoderEvent(delta=1), EncoderEvent(delta=2))
    assert spotify.texts[-1].startswith("75%")
    spotify.send(EncoderEvent(delta=50))
    assert spotify.texts[-1].startswith("100%")

    spotify.receive_state(PLAYING)
    assert spotify.texts[-1].startswith("60%")


def test_encoder_does_nothing_when_device_reports_no_volume(spotify: SpotifyHarness) -> None:
    spotify.receive_state(PLAYING.model_copy(update={"volume_percent": None}))
    assert spotify.send(EncoderEvent(delta=1)) == []


@pytest.mark.parametrize(
    ("status", "title", "hints", "command"),
    [
        (
            SpotifyStatus.UNLINKED,
            "Spotify",
            Hints(green="Login", red="Hold:Menu"),
            SpotifyRequestLoginCmd(),
        ),
        (
            SpotifyStatus.NO_DEVICES,
            "No device",
            Hints(green="Open PC", red="Lists"),
            SpotifyOpenPcAppCmd(),
        ),
    ],
)
def test_setup_notices_offer_the_next_step(
    spotify: SpotifyHarness,
    status: SpotifyStatus,
    title: str,
    hints: Hints,
    command: SpotifyCommand,
) -> None:
    spotify.receive_state(SpotifyStatePayload(status=status))
    assert spotify.texts[0] == title
    assert spotify.hints == hints
    assert spotify.send(GREEN, GREEN_DOUBLE, RED_DOUBLE, EncoderEvent(delta=1)) == [command]


def test_playlists_open_only_for_linked_account(spotify: SpotifyHarness) -> None:
    spotify.receive_state(SpotifyStatePayload(status=SpotifyStatus.UNLINKED))
    spotify.send(RED)
    assert spotify.view() == ViewId.LINK_ACCOUNT

    spotify.receive_state(SpotifyStatePayload(status=SpotifyStatus.NO_DEVICES))
    spotify.send(RED)
    assert spotify.view() == ViewId.PLAYLISTS

    # Losing the account closes lists that belonged to it
    spotify.receive_state(SpotifyStatePayload(status=SpotifyStatus.UNLINKED))
    assert spotify.view() == ViewId.LINK_ACCOUNT


def test_playlists_header_names_source_of_selected_playlist(spotify: SpotifyHarness) -> None:
    spotify.send(RED)
    assert spotify.texts == ["For you", "1/3", "Evening", "Downtempo", "Ulubione"]
    spotify.send(EncoderEvent(delta=1))
    assert spotify.texts[:2] == ["Chill picks", "2/3"]
    spotify.send(EncoderEvent(delta=1))
    assert spotify.texts[:2] == ["My playlists", "3/3"]


def test_playing_selected_playlist_returns_to_now_playing(spotify: SpotifyHarness) -> None:
    for gesture in (GREEN, GREEN_DOUBLE):
        commands = spotify.send(RED, EncoderEvent(delta=1), gesture)
        assert commands == [SpotifyPlayPlaylistCmd(playlist_uri="u:2")]
        assert spotify.view() == ViewId.NOW_PLAYING


def test_selected_playlist_survives_reordering(spotify: SpotifyHarness) -> None:
    spotify.send(RED, EncoderEvent(delta=1))
    reordered = PLAYLISTS.model_copy(update={"items": tuple(reversed(PLAYLISTS.items))})
    spotify.receive(PcTopics.SPOTIFY_PLAYLISTS, reordered)
    assert spotify.send(GREEN) == [SpotifyPlayPlaylistCmd(playlist_uri="u:2")]


def test_playlists_can_be_refreshed(spotify: SpotifyHarness) -> None:
    assert spotify.send(RED, GREEN_LONG) == [SpotifyRefreshCmd()]
    assert spotify.view() == ViewId.PLAYLISTS

    spotify.receive(PcTopics.SPOTIFY_PLAYLISTS, SpotifyPlaylistsPayload())
    assert spotify.texts[0] == "No playlists"
    assert spotify.hints.green == "Refresh"
    assert spotify.send(GREEN) == [SpotifyRefreshCmd()]


def test_devices_opened_by_user_transfer_playback(spotify: SpotifyHarness) -> None:
    spotify.send(RED, RED_DOUBLE)
    assert spotify.view() == ViewId.DEVICES
    # The active device is preselected
    assert spotify.texts == ["Devices", "2/2", "Phone", "Desktop PC"]

    # State updates do not close a list the user opened
    spotify.receive_state(PLAYING)
    assert spotify.view() == ViewId.DEVICES

    commands = spotify.send(EncoderEvent(delta=-1), GREEN)
    assert commands == [SpotifySelectDeviceCmd(device_id="phone")]
    assert spotify.view() == ViewId.NOW_PLAYING



def test_back_from_devices_returns_to_previous_view(spotify: SpotifyHarness) -> None:
    spotify.send(RED, EncoderEvent(delta=2), RED_DOUBLE)
    assert spotify.send(RED) == []
    assert spotify.view() == ViewId.PLAYLISTS
    # The list looks the way the user left it
    assert spotify.texts[:2] == ["My playlists", "3/3"]
    spotify.send(RED)
    assert spotify.view() == ViewId.NOW_PLAYING


def test_device_choice_opens_by_itself_and_closes_after_playback_starts(
    spotify: SpotifyHarness,
) -> None:
    spotify.send(RED)
    spotify.receive_state(CHOOSE_DEVICE)
    assert spotify.view() == ViewId.DEVICES
    assert spotify.texts[0] == "Choose device"
    assert spotify.hints == Hints(green="Select", red="Cancel")

    assert spotify.send(GREEN) == [SpotifySelectDeviceCmd(device_id="pc")]
    assert spotify.view() == ViewId.DEVICES
    spotify.receive_state(PLAYING)
    assert spotify.view() == ViewId.NOW_PLAYING


def test_device_choice_can_be_cancelled(spotify: SpotifyHarness) -> None:
    spotify.receive_state(CHOOSE_DEVICE)
    assert spotify.send(RED) == [SpotifyCancelPendingCmd()]
    assert spotify.view() == ViewId.NOW_PLAYING


def test_device_choice_reopens_if_playback_still_waits(spotify: SpotifyHarness) -> None:
    # E.g. the cancel command was lost and the user pressed play again
    spotify.receive_state(CHOOSE_DEVICE)
    spotify.send(RED, GREEN)
    spotify.receive_state(CHOOSE_DEVICE)
    assert spotify.view() == ViewId.DEVICES


def test_leaving_app_abandons_waiting_playback(spotify: SpotifyHarness) -> None:
    spotify.send(RED)
    spotify.app.on_exit(spotify.ctx)
    assert spotify.take_commands() == []

    spotify.app.on_enter(spotify.ctx)
    assert spotify.view() == ViewId.NOW_PLAYING
    assert spotify.take_commands() == []

    for status in (SpotifyStatus.CHOOSE_DEVICE, SpotifyStatus.NO_DEVICES):
        spotify.receive_state(SpotifyStatePayload(status=status))
        spotify.app.on_exit(spotify.ctx)
        assert spotify.take_commands() == [SpotifyCancelPendingCmd()]


def test_entering_app_continues_waiting_device_choice(spotify: SpotifyHarness) -> None:
    spotify.receive_state(CHOOSE_DEVICE)
    spotify.app.on_enter(spotify.ctx)
    assert spotify.view() == ViewId.DEVICES


def test_artist_and_track_scroll_but_details_stay_still(spotify: SpotifyHarness) -> None:
    screen = spotify.app.compose(spotify.ctx)
    assert isinstance(screen, Column)
    assert [line.overflow for line in screen.children if isinstance(line, Text)] == [
        Overflow.SCROLL,
        Overflow.SCROLL,
        Overflow.ELLIPSIS,
    ]
