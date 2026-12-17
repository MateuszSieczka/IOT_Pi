from pi_device.apps.spotify.controls import (
    LINK_ACCOUNT_CONTROLS,
    NO_DEVICE_CONTROLS,
    SetupAction,
)
from pi_device.apps.spotify.view import OPEN_PLAYLISTS, SpotifyReaction, SpotifyView
from pi_device.apps.views import Controls
from pi_device.spotify.models import SpotifyCommand, SpotifyLaunchOnPcCmd, SpotifyRequestLoginCmd
from pi_device.ui.layout import Element, message
from pi_device.ui.theme import COLOR_MUTED, COLOR_OFFLINE


class SetupView(SpotifyView[SetupAction]):
    """Message saying why music cannot play yet, with the step that helps, if there is one."""

    def __init__(
        self,
        controls: Controls[SetupAction],
        *,
        screen: Element,
        step_label: str = "",
        step: SpotifyCommand | None = None,
    ) -> None:
        super().__init__(controls.values(), controls)
        self._screen = screen
        self._step_label = step_label
        self._step = step

    def perform(self, action: SetupAction, delta: int) -> SpotifyReaction:
        match action:
            case SetupAction.CONTINUE:
                return SpotifyReaction(command=self._step)
            case SetupAction.OPEN_PLAYLISTS:
                return OPEN_PLAYLISTS

    def label(self, action: SetupAction) -> str:
        match action:
            case SetupAction.CONTINUE:
                return self._step_label
            case SetupAction.OPEN_PLAYLISTS:
                return "Lists"

    def compose(self) -> Element:
        return self._screen


def create_connecting_view() -> SetupView:
    return SetupView({}, screen=message("Spotify", "Connecting...", COLOR_MUTED))


def create_offline_view() -> SetupView:
    return SetupView({}, screen=message("No internet", "Trying again...", COLOR_OFFLINE))


def create_link_account_view() -> SetupView:
    return SetupView(
        LINK_ACCOUNT_CONTROLS,
        screen=message("Spotify", "Not linked", COLOR_OFFLINE),
        step_label="Login",
        step=SpotifyRequestLoginCmd(),
    )


def create_no_device_view() -> SetupView:
    return SetupView(
        NO_DEVICE_CONTROLS,
        screen=message("No device", "Open Spotify", COLOR_MUTED),
        step_label="Open PC",
        step=SpotifyLaunchOnPcCmd(),
    )
