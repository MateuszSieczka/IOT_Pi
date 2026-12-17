from pi_device.apps.base import MENU_HINT, AppContext, GizmoApp, Hints
from pi_device.color import RgbColor
from pi_device.ui.layout import Layout, message
from shared.protocol import AppMode


class PlaceholderApp(GizmoApp):
    """Stub view for apps that are not implemented yet (HOME, POMODORO)."""

    def __init__(
        self,
        mode: AppMode,
        title: str,
        short_tag: str,
        accent: RgbColor = (120, 190, 255),
    ) -> None:
        self.mode = mode
        self.title = title
        self.short_tag = short_tag
        self._accent = accent

    def compose(self, ctx: AppContext) -> Layout:
        return message(self.title, "Coming soon", self._accent)

    def get_hints(self, ctx: AppContext) -> Hints:
        return Hints(red=MENU_HINT)
