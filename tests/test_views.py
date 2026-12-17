from enum import StrEnum
from typing import Any, Final

import pytest

from pi_device.apps.base import APP_MENU_HINT, AppContext, Hints
from pi_device.apps.views import (
    Action,
    Actions,
    Back,
    Controls,
    Effect,
    GoHome,
    Navigator,
    Open,
    Reaction,
    View,
    ViewApp,
    react,
)
from pi_device.input_events import ButtonEvent, EncoderEvent, InputEvent, RfidEvent
from pi_device.ui.icons import InlineIcon
from pi_device.ui.layout import Element, ListBox, Symbol, message
from pi_device.ui.theme import COLOR_GREEN, COLOR_RED, COLOR_TEXT
from shared.controls import MappingSlot
from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import PayloadT, PiOwner, TopicSpec
from shared.protocol import AppMode, ButtonControl, ButtonGesture


class Page(StrEnum):
    HOME = "home"
    OTHER_HOME = "other_home"
    LIST = "list"
    DETAILS = "details"


class ActionId(StrEnum):
    OPEN_LIST = "open_list"
    OPEN_DETAILS = "open_details"
    BACK = "back"
    GO_HOME = "go_home"
    TURN = "turn"


class RecordingView(View[ActionId, Page, str]):
    def __init__(self, controls: Controls[ActionId]) -> None:
        super().__init__(ActionId, controls)
        self.opened = 0
        self.impossible: set[ActionId] = set()

    def on_open(self) -> None:
        self.opened += 1

    def actions(self) -> Actions[ActionId, Page, str]:
        effects: dict[ActionId, Effect[Page, str]] = {
            ActionId.OPEN_LIST: react(navigate=Open(Page.LIST)),
            ActionId.OPEN_DETAILS: react(navigate=Open(Page.DETAILS)),
            ActionId.BACK: react(navigate=Back()),
            ActionId.GO_HOME: react("left", GoHome()),
            ActionId.TURN: lambda movement: Reaction(command=f"turn {movement}"),
        }
        return {
            action_id: Action(action_id.value, effect, enabled=action_id not in self.impossible)
            for action_id, effect in effects.items()
        }

    def compose(self) -> Element:
        return message("", "")


class NullPublisher(MqttPublisher[PiOwner]):
    def publish(self, topic: TopicSpec[PiOwner, PayloadT], payload: PayloadT) -> None:
        raise AssertionError("views must not publish by themselves")


class SampleApp(ViewApp[Page, str]):
    mode = AppMode.HOME
    title = "Sample"

    def __init__(self, views: dict[Page, View[Any, Page, str]]) -> None:
        super().__init__(views, home=Page.HOME)
        self.sent: list[str] = []

    def send(self, command: str, ctx: AppContext) -> None:
        self.sent.append(command)


GREEN: Final[ButtonEvent] = ButtonEvent(ButtonControl.GREEN, ButtonGesture.SHORT)
GREEN_DOUBLE: Final[ButtonEvent] = ButtonEvent(ButtonControl.GREEN, ButtonGesture.DOUBLE)
GREEN_LONG: Final[ButtonEvent] = ButtonEvent(ButtonControl.GREEN, ButtonGesture.LONG)
RED: Final[ButtonEvent] = ButtonEvent(ButtonControl.RED, ButtonGesture.SHORT)


def test_back_returns_to_previous_view_and_stops_at_home() -> None:
    navigator = Navigator(Page.HOME)
    assert navigator.open(Page.LIST) is True
    assert navigator.open(Page.DETAILS) is True
    navigator.back()
    assert navigator.current == Page.LIST
    navigator.back()
    navigator.back()
    assert (navigator.current, navigator.at_home) == (Page.HOME, True)


def test_opening_already_open_view_goes_back_to_it() -> None:
    navigator = Navigator(Page.HOME)
    navigator.open(Page.LIST)
    navigator.open(Page.DETAILS)
    assert navigator.open(Page.LIST) is False
    navigator.back()
    assert navigator.at_home


def test_home_can_be_replaced_under_open_views() -> None:
    navigator = Navigator(Page.HOME)
    navigator.open(Page.LIST)
    navigator.set_home(Page.OTHER_HOME)
    above_home = navigator.current
    navigator.go_home()
    assert (above_home, navigator.current) == (Page.LIST, Page.OTHER_HOME)


@pytest.mark.parametrize(
    ("event", "command"),
    [
        (EncoderEvent(delta=3), "turn 3"),
        (EncoderEvent(delta=-2), "left"),
        (GREEN, None),
        (RfidEvent(uid="x"), None),
    ],
)
def test_controls_bind_inputs_to_actions(event: InputEvent, command: str | None) -> None:
    # The binding for one direction wins over the one for any rotation
    view = RecordingView(
        {
            MappingSlot.ENCODER_ROTATE: ActionId.TURN,
            MappingSlot.ENCODER_ROTATE_CCW: ActionId.GO_HOME,
        }
    )
    assert view.on_input(event).command == command


def test_disabled_action_has_no_hint_and_does_nothing() -> None:
    view = RecordingView({MappingSlot.GREEN_SHORT: ActionId.GO_HOME})
    assert view.on_input(GREEN) == Reaction("left", GoHome())
    view.impossible = {ActionId.GO_HOME}
    assert view.get_hints().green == ""
    assert view.on_input(GREEN) == Reaction()


def test_app_does_not_start_with_a_forgotten_action() -> None:
    class ForgetfulView(RecordingView):
        def actions(self) -> Actions[ActionId, Page, str]:
            return {ActionId.BACK: Action("Back", react(navigate=Back()))}

    with pytest.raises(ValueError, match="actions in ForgetfulView: open_list, open_details"):
        SampleApp({Page.HOME: ForgetfulView({})})


def test_hints_follow_controls() -> None:
    controls = {MappingSlot.GREEN_SHORT: ActionId.OPEN_LIST, MappingSlot.RED_SHORT: ActionId.BACK}
    assert RecordingView(controls).get_hints() == Hints(green="open_list", red="back")
    assert RecordingView({}).get_hints() == Hints(green="", red=APP_MENU_HINT)


def test_view_app_navigates_sends_commands_and_prepares_only_new_views() -> None:
    redraws: list[None] = []
    ctx = AppContext(
        publisher=NullPublisher(),
        request_redraw=lambda: redraws.append(None),
        open_app_menu=lambda: None,
    )
    home = RecordingView({MappingSlot.GREEN_SHORT: ActionId.OPEN_LIST})
    items = RecordingView(
        {MappingSlot.GREEN_SHORT: ActionId.OPEN_DETAILS, MappingSlot.RED_SHORT: ActionId.BACK}
    )
    details = RecordingView(
        {MappingSlot.RED_SHORT: ActionId.BACK, MappingSlot.GREEN_DOUBLE: ActionId.GO_HOME}
    )
    app = SampleApp({Page.HOME: home, Page.LIST: items, Page.DETAILS: details})

    for event, expected in (
        (GREEN, Page.LIST),
        (GREEN, Page.DETAILS),
        (RED, Page.LIST),
        (GREEN, Page.DETAILS),
        (GREEN_DOUBLE, Page.HOME),
    ):
        app.on_input(event, ctx)
        assert app.current_view == expected
    assert (items.opened, details.opened) == (1, 2)
    assert app.sent == ["left"]
    assert len(redraws) == 5


class MenuHarness:
    """App whose home view binds some of its actions, with helpers to read the menu."""

    def __init__(self) -> None:
        self.app_menu_opened = 0
        self.ctx = AppContext(
            publisher=NullPublisher(),
            request_redraw=lambda: None,
            open_app_menu=self._count_app_menu,
        )
        self.home = RecordingView(
            {
                MappingSlot.ENCODER_ROTATE: ActionId.TURN,
                MappingSlot.GREEN_SHORT: ActionId.OPEN_LIST,
                MappingSlot.RED_DOUBLE: ActionId.BACK,
            }
        )
        self.app = SampleApp(
            {Page.HOME: self.home, Page.OTHER_HOME: RecordingView({}), Page.LIST: RecordingView({})}
        )

    def _count_app_menu(self) -> None:
        self.app_menu_opened += 1

    def send(self, *events: InputEvent) -> None:
        for event in events:
            self.app.on_input(event, self.ctx)

    def rows(self) -> list[tuple[str, Symbol | None]] | None:
        """Return labels with input symbols, or None when the menu is closed."""
        screen = self.app.compose(self.ctx)
        if not isinstance(screen, ListBox):
            return None
        return [(row.text, row.symbol) for row in screen.rows]


@pytest.fixture
def menu() -> MenuHarness:
    return MenuHarness()


def test_menu_lists_actions_by_input_then_unbound_then_apps(menu: MenuHarness) -> None:
    assert menu.rows() is None
    menu.send(GREEN_LONG)
    assert menu.rows() == [
        ("open_list", Symbol(InlineIcon.PRESS, COLOR_GREEN)),
        ("back", Symbol(InlineIcon.DOUBLE_PRESS, COLOR_RED)),
        ("turn", Symbol(InlineIcon.TURN, COLOR_TEXT)),
        ("open_details", None),
        ("go_home", None),
        ("Apps", Symbol(InlineIcon.HOLD, COLOR_RED)),
    ]
    assert menu.app.get_hints(menu.ctx) == Hints(green="OK", red="Back")


def test_menu_performs_selected_action_and_closes(menu: MenuHarness) -> None:
    menu.send(GREEN_LONG, EncoderEvent(delta=4), GREEN)
    assert menu.app.sent == ["left"]
    assert menu.rows() is None

    # It opens at the top again, whatever was selected before
    menu.send(GREEN_LONG, GREEN)
    assert menu.app.current_view == Page.LIST


@pytest.mark.parametrize("event", [RED, GREEN_LONG])
def test_menu_can_be_closed_without_doing_anything(menu: MenuHarness, event: InputEvent) -> None:
    menu.send(GREEN_LONG, event)
    assert menu.rows() is None
    assert (menu.app.sent, menu.app.current_view) == ([], Page.HOME)


def test_menu_leads_to_the_app_menu(menu: MenuHarness) -> None:
    menu.send(GREEN_LONG, EncoderEvent(delta=9), GREEN)
    assert menu.app_menu_opened == 1
    assert (menu.rows(), menu.app.current_view) == (None, Page.HOME)


def test_menu_follows_view_and_keeps_selected_action(menu: MenuHarness) -> None:
    menu.send(GREEN_LONG, EncoderEvent(delta=4))
    menu.home.impossible = {ActionId.OPEN_DETAILS}
    rows = menu.rows()
    assert rows is not None and rows[3] == ("go_home", None)
    menu.send(GREEN)
    assert menu.app.sent == ["left"]


def test_menu_closes_when_another_view_appears(menu: MenuHarness) -> None:
    menu.send(GREEN_LONG)
    menu.app.open_view(Page.HOME)
    assert menu.rows() is not None

    menu.app.open_view(Page.LIST)
    assert menu.rows() is None
    # Nor does it come back together with the view it was opened for
    menu.app._navigator.back()
    assert (menu.app.current_view, menu.rows()) == (Page.HOME, None)


def test_menu_does_not_wait_for_the_user_to_come_back_to_the_app(menu: MenuHarness) -> None:
    menu.send(GREEN_LONG)
    menu.app.on_exit(menu.ctx)
    menu.app.on_enter(menu.ctx)
    assert menu.rows() is None
