from pi_device.apps.app_control import AppControlApp
from pi_device.apps.base import GizmoApp
from pi_device.apps.placeholder import PlaceholderApp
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


def create_default_registry() -> AppRegistry:
    registry = AppRegistry()
    registry.register(AppControlApp())
    registry.register(PlaceholderApp(AppMode.HOME, "Home", "HOME", accent=(110, 225, 175)))
    registry.register(PlaceholderApp(AppMode.SPOTIFY, "Spotify", "SPOT", accent=(46, 213, 115)))
    registry.register(PlaceholderApp(AppMode.POMODORO, "Pomodoro", "POMO", accent=(255, 120, 100)))
    return registry
