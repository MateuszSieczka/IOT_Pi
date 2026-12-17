from pi_device.apps.spotify.controls import (
    LINK_ACCOUNT_CONTROLS,
    NO_DEVICE_CONTROLS,
    SetupAction,
)
from pi_device.apps.spotify.view import OPEN_PLAYLISTS, SpotifyActions, SpotifyView
from pi_device.apps.views import Action, Controls, react
from pi_device.spotify.models import SpotifyLaunchOnPcCmd, SpotifyRequestLoginCmd
from pi_device.ui.layout import Element, message
from pi_device.ui.theme import COLOR_MUTED, COLOR_OFFLINE


class SetupView(SpotifyView[SetupAction]):
    """Message saying why music cannot play yet, with the actions that help."""

    def __init__(
        self,
        screen: Element,
        actions: SpotifyActions[SetupAction],
        controls: Controls[SetupAction],
    ) -> None:
        super().__init__(controls.values(), controls)
        self._screen = screen
        self._actions = actions

    def actions(self) -> SpotifyActions[SetupAction]:
        return self._actions

    def compose(self) -> Element:
        return self._screen


def create_connecting_view() -> SetupView:
    return SetupView(message("Spotify", "Connecting...", COLOR_MUTED), actions={}, controls={})


def create_offline_view() -> SetupView:
    return SetupView(
        message("No internet", "Trying again...", COLOR_OFFLINE), actions={}, controls={}
    )


def create_link_account_view() -> SetupView:
    return SetupView(
        message("Spotify", "Not linked", COLOR_OFFLINE),
        actions={SetupAction.LOG_IN: Action("Login", react(SpotifyRequestLoginCmd()))},
        controls=LINK_ACCOUNT_CONTROLS,
    )


def create_no_device_view() -> SetupView:
    return SetupView(
        message("No device", "Open Spotify", COLOR_MUTED),
        actions={
            SetupAction.LAUNCH_ON_PC: Action("Open PC", react(SpotifyLaunchOnPcCmd())),
            SetupAction.OPEN_PLAYLISTS: Action("Lists", OPEN_PLAYLISTS),
        },
        controls=NO_DEVICE_CONTROLS,
    )
