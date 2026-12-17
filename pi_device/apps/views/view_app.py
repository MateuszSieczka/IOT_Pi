from abc import abstractmethod
from collections.abc import Mapping
from typing import Any, Generic

from pi_device.apps.base import AppContext, GizmoApp, Hints
from pi_device.apps.views.navigation import Back, GoHome, Navigator, Open, ViewIdT
from pi_device.apps.views.view import CommandT, View
from pi_device.input_events import InputEvent
from pi_device.ui.layout import Element


class ViewApp(GizmoApp, Generic[ViewIdT, CommandT]):
    """App made of several views, showing one at a time."""

    def __init__(
        self, views: Mapping[ViewIdT, View[Any, ViewIdT, CommandT]], home: ViewIdT
    ) -> None:
        self._views = views
        self._navigator = Navigator(home)

    @abstractmethod
    def send(self, command: CommandT, ctx: AppContext) -> None:
        """Carry out a command requested by a view."""

    @property
    def current_view(self) -> ViewIdT:
        return self._navigator.current

    def open_view(self, view: ViewIdT) -> None:
        if self._navigator.open(view):
            self._views[view].on_open()

    def on_enter(self, ctx: AppContext) -> None:
        self._navigator.go_home()

    def on_input(self, event: InputEvent, ctx: AppContext) -> None:
        reaction = self._views[self.current_view].on_input(event)
        match reaction.navigate:
            case Open(view=view):
                self.open_view(view)
            case Back():
                self._navigator.back()
            case GoHome():
                self._navigator.go_home()
        if reaction.command is not None:
            self.send(reaction.command, ctx)
        ctx.request_redraw()

    def compose(self, ctx: AppContext) -> Element:
        return self._views[self.current_view].compose()

    def get_hints(self, ctx: AppContext) -> Hints:
        return self._views[self.current_view].get_hints()
