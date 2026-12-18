from pi_device.apps.spotify.controls import DEVICES_CONTROLS, DevicesAction
from pi_device.apps.spotify.view import SpotifyActions, SpotifyReaction, SpotifyView
from pi_device.apps.views import Action, Back, GoHome, RotaryAction, react
from pi_device.spotify.models import (
    SpotifyCancelPendingCmd,
    SpotifyDevice,
    SpotifyDevices,
    SpotifySelectDeviceCmd,
)
from pi_device.ui.layout import Element, ListBox, ListRow, message
from pi_device.ui.selectable_list import SelectableList
from pi_device.ui.theme import COLOR_GREEN, COLOR_MUTED


class DevicesView(SpotifyView[DevicesAction]):
    """Spotify Connect devices, opened by the user or when playback waits for a choice."""

    def __init__(self) -> None:
        super().__init__(DevicesAction, DEVICES_CONTROLS)
        self._devices: SelectableList[SpotifyDevice] = SelectableList(key=lambda item: item.id)
        self._playback_waits = False

    def update(self, devices: SpotifyDevices) -> None:
        self._devices.replace_items(devices.items)

    def set_playback_waits(self, waits: bool) -> None:
        """Tell the view whether leaving it abandons playback waiting for a device."""
        self._playback_waits = waits

    def on_open(self) -> None:
        self._devices.select_top()
        self._devices.select_first(lambda device: device.is_active)

    def actions(self) -> SpotifyActions[DevicesAction]:
        waits = self._playback_waits
        return {
            DevicesAction.SELECT: Action(
                "Select", self._use_selected, enabled=not self._devices.is_empty
            ),
            DevicesAction.BACK: Action(
                "Cancel" if waits else "Back",
                react(SpotifyCancelPendingCmd() if waits else None, Back()),
            ),
            DevicesAction.SCROLL: RotaryAction("Scroll", self._scroll),
        }

    def _use_selected(self) -> SpotifyReaction:
        # While playback waits, the app closes this view once the player reports the new state.
        return SpotifyReaction(
            command=SpotifySelectDeviceCmd(self._devices.selected.id),
            navigate=None if self._playback_waits else GoHome(),
        )

    def _scroll(self, movement: int) -> SpotifyReaction:
        self._devices.move(movement)
        return SpotifyReaction()

    def compose(self) -> Element:
        if self._devices.is_empty:
            return message("No devices", "Open Spotify", COLOR_MUTED)
        return ListBox(
            title="Choose device" if self._playback_waits else "Devices",
            rows=tuple(
                ListRow(device.name, COLOR_GREEN if device.is_active else COLOR_MUTED)
                for device in self._devices.items
            ),
            selected_index=self._devices.selected_index,
        )
