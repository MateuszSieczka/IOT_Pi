from pi_device.apps.spotify.controls import (
    LINK_ACCOUNT_CONTROLS,
    NO_DEVICE_CONTROLS,
    SetupAction,
)
from pi_device.apps.spotify.view import SpotifyReaction, SpotifyView, ViewId
from pi_device.apps.views import Controls, Open
from pi_device.ui.layout import Element, message
from pi_device.ui.theme import COLOR_GREEN, COLOR_OFFLINE
from shared.protocol import SpotifyCommand, SpotifyOpenPcAppCmd, SpotifyRequestLoginCmd


class SetupView(SpotifyView[SetupAction]):
    """Message with the one step missing before music can play."""

    def __init__(
        self,
        controls: Controls[SetupAction],
        *,
        screen: Element,
        step_label: str,
        step: SpotifyCommand,
    ) -> None:
        super().__init__(controls)
        self._screen = screen
        self._step_label = step_label
        self._step = step

    def perform(self, action: SetupAction, delta: int) -> SpotifyReaction:
        match action:
            case SetupAction.CONTINUE:
                return SpotifyReaction(command=self._step)
            case SetupAction.OPEN_PLAYLISTS:
                return SpotifyReaction(navigate=Open(ViewId.PLAYLISTS))

    def label(self, action: SetupAction) -> str:
        match action:
            case SetupAction.CONTINUE:
                return self._step_label
            case SetupAction.OPEN_PLAYLISTS:
                return "Lists"

    def compose(self) -> Element:
        return self._screen


def create_link_account_view() -> SetupView:
    return SetupView(
        LINK_ACCOUNT_CONTROLS,
        screen=message("Spotify", "Not linked", COLOR_GREEN),
        step_label="Login",
        step=SpotifyRequestLoginCmd(),
    )


def create_no_device_view() -> SetupView:
    return SetupView(
        NO_DEVICE_CONTROLS,
        screen=message("No device", "Open Spotify", COLOR_OFFLINE),
        step_label="Open PC",
        step=SpotifyOpenPcAppCmd(),
    )
