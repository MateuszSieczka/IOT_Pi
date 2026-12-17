from pi_device.apps.base import APP_MENU_HINT, AppContext, GizmoApp, Hints
from pi_device.color import RgbColor
from pi_device.ui.icons import Icon, InlineIcon
from pi_device.ui.layout import Element, message
from shared.protocol import AppMode


class PlaceholderApp(GizmoApp):
    """Stub view for apps that are not implemented yet (HOME, POMODORO)."""

    needs_pc = True

    def __init__(
        self,
        mode: AppMode,
        title: str,
        *,
        icon: Icon,
        status_icon: InlineIcon,
        accent: RgbColor = (120, 190, 255),
    ) -> None:
        self.mode = mode
        self.title = title
        self.icon = icon
        self.status_icon = status_icon
        self.accent = accent

    def compose(self, ctx: AppContext) -> Element:
        return message(self.title, "Coming soon", self.accent)

    def get_hints(self, ctx: AppContext) -> Hints:
        return Hints(red=APP_MENU_HINT)
