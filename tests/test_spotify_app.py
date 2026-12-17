from dataclasses import replace
from typing import Final

import pytest
from fake_apps import (
    GREEN,
    GREEN_DOUBLE,
    GREEN_LONG,
    RED,
    RED_DOUBLE,
    RecordingSpotify,
    create_context,
)

from pi_device.apps.base import APP_MENU_HINT, Hint, Hints
from pi_device.apps.spotify import SpotifyApp
from pi_device.apps.spotify.view import ViewId
from pi_device.input_events import EncoderEvent, InputEvent
from pi_device.spotify.models import (
    SpotifyCancelPendingCmd,
    SpotifyCommand,
    SpotifyDevice,
    SpotifyDevices,
    SpotifyLaunchOnPcCmd,
    SpotifyNextCmd,
    SpotifyOpenPlaylistsCmd,
    SpotifyPlaylist,
    SpotifyPlaylists,
    SpotifyPlayPauseCmd,
    SpotifyPlayPlaylistCmd,
    SpotifyPreviousCmd,
    SpotifyRefreshPlaylistsCmd,
    SpotifyRequestLoginCmd,
    SpotifySelectDeviceCmd,
    SpotifyState,
    SpotifyStatus,
    SpotifyUpdate,
    SpotifyVolumeDeltaCmd,
)
from pi_device.ui.layout import Column, Element, ListBox, StatusLine, Text
from shared.controls import MappingSlot
from shared.protocol import Mood

# Devices are reachable only from the action menu of the Now Playing view
TO_DEVICES: Final[tuple[InputEvent, ...]] = (GREEN_LONG, EncoderEvent(delta=5), GREEN)

PLAYING: Final[SpotifyState] = SpotifyState(
    status=SpotifyStatus.PLAYING,
    track_name="Nie ma fal",
    artist_name="Dawid Podsiadło",
    volume_percent=60,
    device_name="Desktop PC",
    mood=Mood.CHILL,
    temperature_c=21.0,
)
CHOOSE_DEVICE: Final[SpotifyState] = SpotifyState(status=SpotifyStatus.CHOOSE_DEVICE)
PLAYLISTS: Final[SpotifyPlaylists] = SpotifyPlaylists(
    mood=Mood.CHILL,
    learned=(SpotifyPlaylist(uri="u:1", name="Evening"),),
    discovered=(
        SpotifyPlaylist(uri="u:2", name="Downtempo"),
        SpotifyPlaylist(uri="u:3", name="Chillhop"),
    ),
)
DEVICES: Final[SpotifyDevices] = SpotifyDevices(
    items=(
        SpotifyDevice(id="phone", name="Phone"),
        SpotifyDevice(id="pc", name="Desktop PC", is_active=True),
    )
)


def _texts(element: Element) -> list[str]:
    match element:
        case Text(content=content):
            return [content]
        case Column(children=children):
            return [text for child in children for text in _texts(child)]
        case StatusLine(items=items):
            return [item.text for item in items]
        case ListBox(title=title, rows=rows, selected_index=index):
            return [title, f"{index + 1}/{len(rows)}", *(row.text for row in rows)]
        case _:
            raise AssertionError(f"Unexpected element: {element}")


class SpotifyHarness:
    """Runs SpotifyApp without a device; the PC is off all the time."""

    def __init__(self) -> None:
        self.spotify = RecordingSpotify()
        self.app = SpotifyApp(self.spotify)
        self.ctx = create_context()

    def receive(self, *updates: SpotifyUpdate) -> None:
        for update in updates:
            self.app.show(update, self.ctx)

    def send(self, *events: InputEvent) -> list[SpotifyCommand]:
        """Deliver input events and return the commands they caused."""
        for event in events:
            self.app.on_input(event, self.ctx)
        return self.take_commands()

    def take_commands(self) -> list[SpotifyCommand]:
        commands, self.spotify.commands = self.spotify.commands, []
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
    harness.receive(PLAYLISTS, DEVICES, PLAYING)
    return harness


def test_now_playing_shows_track_volume_mood_and_device(spotify: SpotifyHarness) -> None:
    assert spotify.texts == ["Dawid Podsiadło", "Nie ma fal", "60%", "Chill"]
    assert spotify.app.get_status_text(spotify.ctx) == "Desktop PC"
    assert spotify.hints == Hints(
        green=Hint("Pause", MappingSlot.GREEN_SHORT), red=Hint("Lists", MappingSlot.RED_SHORT)
    )
    badge = spotify.app.get_status_badge(spotify.ctx)
    assert badge is not None and badge.text == "♪"

    spotify.receive(replace(PLAYING, status=SpotifyStatus.PAUSED))
    assert spotify.hints.green == Hint("Play", MappingSlot.GREEN_SHORT)
    assert spotify.app.get_status_badge(spotify.ctx) is None


def test_idle_player_shows_surroundings(spotify: SpotifyHarness) -> None:
    spotify.receive(
        SpotifyState(
            status=SpotifyStatus.IDLE, mood=Mood.COZY, temperature_c=17.6
        )
    )
    assert spotify.texts == ["Spotify", "Nothing playing", "Cozy", "18°C"]
    assert spotify.app.get_status_text(spotify.ctx) == ""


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


def test_volume_is_previewed_until_spotify_answers(spotify: SpotifyHarness) -> None:
    spotify.send(EncoderEvent(delta=1), EncoderEvent(delta=2))
    assert spotify.texts[2].startswith("75%")
    spotify.send(EncoderEvent(delta=50))
    assert spotify.texts[2].startswith("100%")

    spotify.receive(PLAYING)
    assert spotify.texts[2].startswith("60%")

    # Some devices do not let others change their volume
    spotify.receive(replace(PLAYING, volume_percent=None))
    assert spotify.send(EncoderEvent(delta=1)) == []


@pytest.mark.parametrize(
    ("status", "title", "hints", "command"),
    [
        (
            SpotifyStatus.UNLINKED,
            "Spotify",
            Hints(green=Hint("Login", MappingSlot.GREEN_SHORT), red=APP_MENU_HINT),
            SpotifyRequestLoginCmd(),
        ),
        (
            SpotifyStatus.NO_DEVICES,
            "No device",
            Hints(
                green=Hint("Open PC", MappingSlot.GREEN_SHORT),
                red=Hint("Lists", MappingSlot.RED_SHORT),
            ),
            SpotifyLaunchOnPcCmd(),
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
    spotify.receive(SpotifyState(status=status))
    assert spotify.texts[0] == title
    assert spotify.hints == hints
    assert spotify.send(GREEN, GREEN_DOUBLE, RED_DOUBLE, EncoderEvent(delta=1)) == [command]


def test_playlists_open_only_for_linked_account(spotify: SpotifyHarness) -> None:
    spotify.receive(SpotifyState(status=SpotifyStatus.UNLINKED))
    spotify.send(RED)
    assert spotify.view() == ViewId.LINK_ACCOUNT
    assert not spotify.app.is_connected(spotify.ctx)

    spotify.receive(SpotifyState(status=SpotifyStatus.NO_DEVICES))
    spotify.send(RED)
    assert spotify.view() == ViewId.PLAYLISTS
    assert spotify.app.is_connected(spotify.ctx)

    # Losing the account closes lists that belonged to it
    spotify.receive(SpotifyState(status=SpotifyStatus.UNLINKED))
    assert spotify.view() == ViewId.LINK_ACCOUNT


def test_learned_playlists_come_first_under_their_own_title(spotify: SpotifyHarness) -> None:
    spotify.send(RED)
    assert spotify.texts == ["For you", "1/3", "Evening", "Downtempo", "Chillhop"]
    spotify.send(EncoderEvent(delta=1))
    assert spotify.texts[:2] == ["Chill picks", "2/3"]


def test_playing_selected_playlist_returns_to_now_playing(spotify: SpotifyHarness) -> None:
    for gesture in (GREEN, GREEN_DOUBLE):
        assert spotify.send(RED) == [SpotifyOpenPlaylistsCmd()]
        commands = spotify.send(EncoderEvent(delta=1), gesture)
        assert commands == [SpotifyPlayPlaylistCmd(playlist_uri="u:2")]
        assert spotify.view() == ViewId.NOW_PLAYING


def test_nothing_can_be_played_while_playlists_are_loading(spotify: SpotifyHarness) -> None:
    spotify.send(RED)
    spotify.receive(SpotifyPlaylists(loading=True))
    assert spotify.texts == ["Playlists", "Loading..."]
    assert spotify.hints == Hints(red=Hint("Back", MappingSlot.RED_SHORT))
    assert spotify.send(EncoderEvent(delta=1), GREEN) == []
    assert spotify.view() == ViewId.PLAYLISTS

    spotify.receive(PLAYLISTS)
    assert spotify.texts[:2] == ["For you", "1/3"]

    spotify.receive(SpotifyPlaylists())
    assert spotify.texts[0] == "No playlists"


def test_menu_lists_what_is_possible_at_the_moment(spotify: SpotifyHarness) -> None:
    spotify.send(GREEN_LONG)
    actions = ["Pause", "Next", "Lists", "Previous", "Volume", "Devices", "Apps"]
    assert spotify.texts == ["Actions", "1/7", *actions]
    # Volume needs a turn of the encoder; in the menu it only tells how to change it
    assert spotify.send(EncoderEvent(delta=4), GREEN) == []

    spotify.receive(replace(PLAYING, status=SpotifyStatus.PAUSED, volume_percent=None))
    spotify.send(GREEN_LONG)
    assert spotify.texts[2:] == ["Play", "Next", "Lists", "Previous", "Devices", "Apps"]

    spotify.send(RED, RED, GREEN_LONG)
    assert spotify.texts[2:] == ["Play", "Back", "Scroll", "Refresh", "Apps"]
    assert spotify.send(EncoderEvent(delta=3), GREEN) == [SpotifyRefreshPlaylistsCmd()]


def test_menu_gives_way_to_device_choice(spotify: SpotifyHarness) -> None:
    spotify.send(GREEN_LONG)
    spotify.receive(PLAYING)
    assert spotify.texts[0] == "Actions"
    spotify.receive(CHOOSE_DEVICE)
    assert spotify.texts[0] == "Choose device"


def test_devices_opened_by_user_transfer_playback(spotify: SpotifyHarness) -> None:
    spotify.send(*TO_DEVICES)
    assert spotify.view() == ViewId.DEVICES
    # The active device is preselected
    assert spotify.texts == ["Devices", "2/2", "Phone", "Desktop PC"]

    # State updates do not close a list the user opened
    spotify.receive(PLAYING)
    assert spotify.view() == ViewId.DEVICES

    commands = spotify.send(EncoderEvent(delta=-1), GREEN)
    assert commands == [SpotifySelectDeviceCmd(device_id="phone")]
    assert spotify.view() == ViewId.NOW_PLAYING


@pytest.mark.parametrize("back", [RED, RED_DOUBLE])
def test_lists_return_to_now_playing(spotify: SpotifyHarness, back: InputEvent) -> None:
    for opening in ((RED,), TO_DEVICES):
        spotify.send(*opening)
        assert spotify.view() != ViewId.NOW_PLAYING
        assert spotify.send(back) == []
        assert spotify.view() == ViewId.NOW_PLAYING


def test_device_choice_opens_by_itself_and_closes_after_playback_starts(
    spotify: SpotifyHarness,
) -> None:
    spotify.send(RED)
    spotify.receive(CHOOSE_DEVICE)
    assert spotify.view() == ViewId.DEVICES
    assert spotify.texts[0] == "Choose device"
    assert spotify.hints == Hints(
        green=Hint("Select", MappingSlot.GREEN_SHORT), red=Hint("Cancel", MappingSlot.RED_SHORT)
    )

    assert spotify.send(GREEN) == [SpotifySelectDeviceCmd(device_id="pc")]
    assert spotify.view() == ViewId.DEVICES
    spotify.receive(PLAYING)
    assert spotify.view() == ViewId.NOW_PLAYING


def test_device_choice_can_be_cancelled(spotify: SpotifyHarness) -> None:
    spotify.receive(CHOOSE_DEVICE)
    assert spotify.send(RED) == [SpotifyCancelPendingCmd()]
    assert spotify.view() == ViewId.NOW_PLAYING


def test_leaving_app_abandons_waiting_playback(spotify: SpotifyHarness) -> None:
    spotify.send(RED)
    spotify.app.on_exit(spotify.ctx)
    assert spotify.take_commands() == []

    spotify.app.on_enter(spotify.ctx)
    assert spotify.view() == ViewId.NOW_PLAYING
    assert spotify.take_commands() == []

    for status in (SpotifyStatus.CHOOSE_DEVICE, SpotifyStatus.NO_DEVICES):
        spotify.receive(SpotifyState(status=status))
        spotify.app.on_exit(spotify.ctx)
        assert spotify.take_commands() == [SpotifyCancelPendingCmd()]


def test_entering_app_continues_waiting_device_choice(spotify: SpotifyHarness) -> None:
    spotify.receive(CHOOSE_DEVICE)
    spotify.app.on_enter(spotify.ctx)
    assert spotify.view() == ViewId.DEVICES
