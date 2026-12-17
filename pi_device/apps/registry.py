from pi_device.apps.app_control import AppControlApp
from pi_device.apps.base import GizmoApp
from pi_device.apps.placeholder import PlaceholderApp
from pi_device.apps.spotify import SpotifyApp
from pi_device.ui.icons import Icon, InlineIcon
from shared.protocol import AppMode


class AppRegistry:
    """Stores registered Mini-OS apps in deterministic switcher order."""

    def __init__(self) -> None:
        self._apps: dict[AppMode, GizmoApp] = {}

    def register(self, app: GizmoApp) -> None:
        self._apps[app.mode] = app

    def get(self, mode: AppMode) -> GizmoApp:
        return self._apps[mode]

    def all(self) -> tuple[GizmoApp, ...]:
        return tuple(self._apps.values())


def create_registry(spotify: SpotifyApp) -> AppRegistry:
    registry = AppRegistry()
    registry.register(AppControlApp())
    registry.register(
        PlaceholderApp(
            AppMode.HOME,
            "Home",
            icon=Icon.HOME,
            status_icon=InlineIcon.HOME,
            accent=(110, 225, 175),
        )
    )
    registry.register(spotify)
    registry.register(
        PlaceholderApp(
            AppMode.POMODORO,
            "Pomodoro",
            icon=Icon.TIMER,
            status_icon=InlineIcon.TIMER,
            accent=(255, 120, 100),
        )
    )
    return registry
