from collections.abc import Callable
from typing import Final

import pystray
from PIL import Image, ImageDraw

from pc_daemon.engine import RuntimeStatus

# Windows refuses a longer one.
TOOLTIP_MAX_LENGTH: Final[int] = 127

# Shown until Gizmo tells which profile is active.
NO_PROFILE: Final[str] = "No profile"


def _build_icon_image(connected: bool) -> Image.Image:
    image = Image.new("RGB", (64, 64), (24, 28, 36))
    draw = ImageDraw.Draw(image)
    ring_color = (46, 204, 113) if connected else (149, 165, 166)
    draw.ellipse((8, 8, 56, 56), outline=ring_color, width=6)
    draw.ellipse((22, 22, 42, 42), fill=ring_color)
    return image


class TrayController:
    """Windows system tray icon for dashboard launch, status, and shutdown."""

    def __init__(
        self,
        on_open_ui: Callable[[], None],
        on_quit: Callable[[], None],
    ) -> None:
        self._on_open_ui = on_open_ui
        self._on_quit = on_quit
        self._connected = False
        self._profile = NO_PROFILE
        self._app = "Desktop"

        self._icon = pystray.Icon(
            name="gizmo",
            icon=_build_icon_image(False),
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
        if status.mqtt_connected != self._connected:
            self._icon.icon = _build_icon_image(status.mqtt_connected)
        self._connected = status.mqtt_connected
        self._profile = status.active_profile or NO_PROFILE
        self._app = status.active_app
        state = "Connected" if status.mqtt_connected else "Disconnected"
        title = f"Gizmo ({state}) - {self._profile} / {self._app}"
        self._icon.title = title[:TOOLTIP_MAX_LENGTH]
        if self._icon.visible:
            self._icon.update_menu()

    def _status_text(self, _item: pystray.MenuItem) -> str:
        return f"MQTT: {'Connected' if self._connected else 'Disconnected'}"

    def _context_text(self, _item: pystray.MenuItem) -> str:
        return f"{self._profile} | {self._app}"

    def _handle_open_ui(self, _icon: object, _item: pystray.MenuItem) -> None:
        self._on_open_ui()

    def _handle_quit(self, _icon: object, _item: pystray.MenuItem) -> None:
        self._icon.stop()
        self._on_quit()
