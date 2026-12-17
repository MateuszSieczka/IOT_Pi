"""Surroundings of a Mini-OS app: inputs, the system context and Spotify that only listens."""

from collections.abc import Callable
from typing import Final

from fake_mqtt import RecordingPublisher

from pi_device.apps import AppContext
from pi_device.input_events import ButtonEvent
from pi_device.spotify.models import SpotifyCommand
from shared.mqtt_topics import PiOwner
from shared.profile_protocol import DEFAULT_PROFILE_ID, Profile
from shared.protocol import ButtonControl, ButtonGesture

GREEN: Final[ButtonEvent] = ButtonEvent(ButtonControl.GREEN, ButtonGesture.SHORT)
GREEN_DOUBLE: Final[ButtonEvent] = ButtonEvent(ButtonControl.GREEN, ButtonGesture.DOUBLE)
GREEN_LONG: Final[ButtonEvent] = ButtonEvent(ButtonControl.GREEN, ButtonGesture.LONG)
RED: Final[ButtonEvent] = ButtonEvent(ButtonControl.RED, ButtonGesture.SHORT)
RED_DOUBLE: Final[ButtonEvent] = ButtonEvent(ButtonControl.RED, ButtonGesture.DOUBLE)
RED_LONG: Final[ButtonEvent] = ButtonEvent(ButtonControl.RED, ButtonGesture.LONG)


def create_context(
    *,
    request_redraw: Callable[[], None] = lambda: None,
    open_app_menu: Callable[[], None] = lambda: None,
) -> AppContext:
    return AppContext(
        publisher=RecordingPublisher[PiOwner](),
        request_redraw=request_redraw,
        open_app_menu=open_app_menu,
        get_profile=lambda: Profile(id=DEFAULT_PROFILE_ID, name="Default"),
    )


class RecordingSpotify:
    """Spotify that only remembers what the app asked for."""

    def __init__(self) -> None:
        self.commands: list[SpotifyCommand] = []
        self.is_active = False

    def execute(self, command: SpotifyCommand) -> None:
        self.commands.append(command)

    def set_active(self, is_active: bool) -> None:
        self.is_active = is_active
