from collections.abc import Callable, Mapping
from typing import Final

import pystray
from PIL import Image

from pc_daemon.engine import RuntimeStatus
from pc_daemon.models import ConnectionState
from pc_daemon.paths import tray_icon_path
from shared.completeness import require_all

# Windows refuses a longer one.
TOOLTIP_MAX_LENGTH: Final[int] = 127

# Shown until Gizmo tells which profile is active.
NO_PROFILE: Final[str] = "No profile"

_STATE_LABELS: Final[Mapping[ConnectionState, str]] = {
    ConnectionState.CONNECTING: "Connecting",
    ConnectionState.BROKER_OFFLINE: "Broker offline",
    ConnectionState.GIZMO_OFFLINE: "Gizmo offline",
    ConnectionState.ONLINE: "Connected",
}
require_all(_STATE_LABELS, ConnectionState, "tray connection state labels")


def _state_label(state: ConnectionState) -> str:
    return _STATE_LABELS[state]


def _load_tray_icon(*, connected: bool) -> Image.Image:
    with Image.open(tray_icon_path(connected=connected)) as img:
        return img.convert("RGBA")


class TrayController:
    """Windows system tray icon for dashboard launch, status, and shutdown."""

    def __init__(
        self,
        on_open_ui: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        self._on_open_ui = on_open_ui
        self._on_quit = on_quit
        self._connection_state = ConnectionState.CONNECTING
        self._pi_online = False
        self._profile = NO_PROFILE
        self._app = "Desktop"

        self._online_icon = _load_tray_icon(connected=True)
        self._offline_icon = _load_tray_icon(connected=False)

        self._icon = pystray.Icon(
            name="gizmo",
            icon=self._offline_icon,
            title="Gizmo - Disconnected",
            menu=pystray.Menu(
                pystray.MenuItem("Open Dashboard", self._handle_open_ui, default=True),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem(self._status_text, lambda _i, _m: None, enabled=False),
                pystray.MenuItem(self._context_text, lambda _i, _m: None, enabled=False),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Quit", self._handle_quit),
            ),
        )

    def run(self) -> None:
        self._icon.run()

    def run_detached(self) -> None:
        """Start the tray icon on its own thread so another GUI loop can own the main thread."""
        self._icon.run_detached()

    def stop(self) -> None:
        self._icon.stop()

    def update_status(self, status: RuntimeStatus) -> None:
        # Every assignment writes the image to a file, so only a different one is worth it.
        if status.pi_online != self._pi_online:
            self._icon.icon = self._online_icon if status.pi_online else self._offline_icon
        self._pi_online = status.pi_online
        self._connection_state = status.connection_state
        self._profile = status.active_profile or NO_PROFILE
        self._app = status.active_app
        state = _state_label(status.connection_state)
        title = f"Gizmo ({state}) - {self._profile} / {self._app}"
        self._icon.title = title[:TOOLTIP_MAX_LENGTH]
        if self._icon.visible:
            self._icon.update_menu()

    def _status_text(self, _item: pystray.MenuItem) -> str:
        return f"Status: {_state_label(self._connection_state)}"

    def _context_text(self, _item: pystray.MenuItem) -> str:
        return f"{self._profile} | {self._app}"

    def _handle_open_ui(self, _icon: object, _item: pystray.MenuItem) -> None:
        self._on_open_ui()

    def _handle_quit(self, _icon: object, _item: pystray.MenuItem) -> None:
        self._icon.stop()
        self._on_quit()
