from pi_device.apps.spotify.controls import DEVICES_CONTROLS, DevicesAction
from pi_device.apps.spotify.view import SpotifyReaction, SpotifyView
from pi_device.apps.views import Back, GoHome
from pi_device.ui.layout import Element, ListBox, ListRow, message
from pi_device.ui.selectable_list import SelectableList
from pi_device.ui.theme import COLOR_GREEN, COLOR_MUTED
from shared.protocol import (
    SpotifyCancelPendingCmd,
    SpotifyDeviceItem,
    SpotifyDevicesPayload,
    SpotifySelectDeviceCmd,
)


class DevicesView(SpotifyView[DevicesAction]):
    """Spotify Connect devices, opened by the user or when playback waits for a choice."""

    def __init__(self) -> None:
        super().__init__(DevicesAction, DEVICES_CONTROLS)
        self._devices: SelectableList[SpotifyDeviceItem] = SelectableList(key=lambda item: item.id)
        self._playback_waits = False

    def update(self, devices: SpotifyDevicesPayload) -> None:
        self._devices.replace_items(devices.items)

    def set_playback_waits(self, waits: bool) -> None:
        """Tell the view whether leaving it abandons playback waiting for a device."""
        self._playback_waits = waits

    def on_open(self) -> None:
        self._devices.select_top()
        self._devices.select_first(lambda device: device.is_active)

    def perform(self, action: DevicesAction, delta: int) -> SpotifyReaction:
        match action:
            case DevicesAction.SCROLL:
                self._devices.move(delta)
                return SpotifyReaction()
            case DevicesAction.SELECT:
                return self._use_selected()
            case DevicesAction.BACK:
                command = SpotifyCancelPendingCmd() if self._playback_waits else None
                return SpotifyReaction(command=command, navigate=Back())

    def _use_selected(self) -> SpotifyReaction:
        selected = self._devices.selected
        if selected is None:
            return SpotifyReaction()
        # While playback waits, the app closes this view once the PC reports the new state.
        return SpotifyReaction(
            command=SpotifySelectDeviceCmd(device_id=selected.id),
            navigate=None if self._playback_waits else GoHome(),
        )

    def label(self, action: DevicesAction) -> str:
        match action:
            case DevicesAction.SCROLL:
                return "Scroll"
            case DevicesAction.SELECT:
                return "Select" if self._devices.selected is not None else ""
            case DevicesAction.BACK:
                return "Cancel" if self._playback_waits else "Back"

    def compose(self) -> Element:
        if self._devices.selected is None:
            return message("No devices", "Open Spotify", COLOR_MUTED)
        return ListBox(
            title="Choose device" if self._playback_waits else "Devices",
            rows=tuple(
                ListRow(device.name, COLOR_GREEN if device.is_active else COLOR_MUTED)
                for device in self._devices.items
            ),
            selected_index=self._devices.selected_index,
        )
