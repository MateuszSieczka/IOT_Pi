from enum import StrEnum

from pi_device.apps.base import GizmoApp, Hints
from pi_device.input_events import ButtonEvent, EncoderEvent, InputEvent
from pi_device.ui.layout import Align, Carousel, Column, Element, Overflow, Text, Tile
from shared.protocol import AppMode, ButtonControl


class SwitcherAction(StrEnum):
    NONE = "none"
    CANCEL = "cancel"
    SELECT = "select"


class AppSwitcher:
    """Modal overlay for switching between registered Gizmo apps."""

    def __init__(self, apps: tuple[GizmoApp, ...]) -> None:
        self._apps = apps
        self._open = False
        self._selected_index = 0

    @property
    def is_open(self) -> bool:
        return self._open

    @property
    def selected_mode(self) -> AppMode:
        return self._apps[self._selected_index].mode

    def open(self, current_mode: AppMode) -> None:
        for idx, app in enumerate(self._apps):
            if app.mode == current_mode:
                self._selected_index = idx
                break
        self._open = True

    def close(self) -> None:
        self._open = False

    def compose(self) -> Element:
        tiles = tuple(Tile(app.title[:1], app.accent, app.icon) for app in self._apps)
        name = Text(
            self._apps[self._selected_index].title, overflow=Overflow.SCROLL, align=Align.CENTER
        )
        return Column((Carousel(tiles, self._selected_index), name), top=0, bottom=2)

    def get_hints(self) -> Hints:
        return Hints(green="OK", red="Back")

    def handle_input(self, event: InputEvent) -> SwitcherAction:
        match event:
            case EncoderEvent(delta=delta) if delta != 0:
                step = 1 if delta > 0 else -1
                self._selected_index = (self._selected_index + step) % len(self._apps)
                return SwitcherAction.NONE
            case ButtonEvent(button=ButtonControl.GREEN):
                self._open = False
                return SwitcherAction.SELECT
            case ButtonEvent(button=ButtonControl.RED):
                self._open = False
                return SwitcherAction.CANCEL
            case _:
                return SwitcherAction.NONE
