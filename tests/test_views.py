from enum import StrEnum
from typing import Any, Final

import pytest

from pi_device.apps.base import MENU_HINT, AppContext, Hints
from pi_device.apps.views import Back, Controls, GoHome, Navigator, Open, Reaction, View, ViewApp
from pi_device.input_events import ButtonEvent, EncoderEvent, InputEvent, RfidEvent
from pi_device.ui.layout import Element, message
from shared.controls import MappingSlot
from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import PayloadT, PiOwner, TopicSpec
from shared.protocol import AppMode, ButtonControl, ButtonGesture


class Page(StrEnum):
    HOME = "home"
    OTHER_HOME = "other_home"
    LIST = "list"
    DETAILS = "details"


class Action(StrEnum):
    OPEN_LIST = "open_list"
    OPEN_DETAILS = "open_details"
    BACK = "back"
    GO_HOME = "go_home"
    TURN = "turn"


class RecordingView(View[Action, Page, str]):
    def __init__(self, controls: Controls[Action]) -> None:
        super().__init__(controls)
        self.opened = 0

    def on_open(self) -> None:
        self.opened += 1

    def perform(self, action: Action, delta: int) -> Reaction[Page, str]:
        match action:
            case Action.OPEN_LIST:
                return Reaction(navigate=Open(Page.LIST))
            case Action.OPEN_DETAILS:
                return Reaction(navigate=Open(Page.DETAILS))
            case Action.BACK:
                return Reaction(navigate=Back())
            case Action.GO_HOME:
                return Reaction(command="left", navigate=GoHome())
            case Action.TURN:
                return Reaction(command=f"turn {delta}")

    def label(self, action: Action) -> str:
        return action.value

    def compose(self) -> Element:
        return message("", "")


class NullPublisher(MqttPublisher[PiOwner]):
    def publish(self, topic: TopicSpec[PiOwner, PayloadT], payload: PayloadT) -> None:
        raise AssertionError("views must not publish by themselves")


class SampleApp(ViewApp[Page, str]):
    mode = AppMode.HOME
    title = "Sample"
    short_tag = "SMPL"

    def __init__(self, views: dict[Page, View[Any, Page, str]]) -> None:
        super().__init__(views, home=Page.HOME)
        self.sent: list[str] = []

    def send(self, command: str, ctx: AppContext) -> None:
        self.sent.append(command)


GREEN: Final[ButtonEvent] = ButtonEvent(ButtonControl.GREEN, ButtonGesture.SHORT)
GREEN_DOUBLE: Final[ButtonEvent] = ButtonEvent(ButtonControl.GREEN, ButtonGesture.DOUBLE)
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
            MappingSlot.ENCODER_ROTATE: Action.TURN,
            MappingSlot.ENCODER_ROTATE_CCW: Action.GO_HOME,
        }
    )
    assert view.on_input(event).command == command


def test_hints_follow_controls() -> None:
    controls = {MappingSlot.GREEN_SHORT: Action.OPEN_LIST, MappingSlot.RED_SHORT: Action.BACK}
    assert RecordingView(controls).get_hints() == Hints(green="open_list", red="back")
    assert RecordingView({}).get_hints() == Hints(green="", red=MENU_HINT)


def test_view_app_navigates_sends_commands_and_prepares_only_new_views() -> None:
    redraws: list[None] = []
    ctx = AppContext(publisher=NullPublisher(), request_redraw=lambda: redraws.append(None))
    home = RecordingView({MappingSlot.GREEN_SHORT: Action.OPEN_LIST})
    items = RecordingView(
        {MappingSlot.GREEN_SHORT: Action.OPEN_DETAILS, MappingSlot.RED_SHORT: Action.BACK}
    )
    details = RecordingView(
        {MappingSlot.RED_SHORT: Action.BACK, MappingSlot.GREEN_DOUBLE: Action.GO_HOME}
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
