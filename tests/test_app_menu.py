import pytest

from pi_device.apps.base import AppContext
from pi_device.apps.placeholder import PlaceholderApp
from pi_device.input_events import EncoderEvent
from pi_device.shell import AppSwitcher, OledRenderer
from pi_device.ui.theme import COLOR_HIGHLIGHT
from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import PayloadT, PiOwner, TopicSpec
from shared.protocol import AppMode


class NullPublisher(MqttPublisher[PiOwner]):
    def publish(self, topic: TopicSpec[PiOwner, PayloadT], payload: PayloadT) -> None:
        pass


@pytest.mark.parametrize("moves", range(6))
def test_selected_app_is_visible_in_menu_longer_than_screen(moves: int) -> None:
    apps = tuple(PlaceholderApp(AppMode.HOME, f"App {number}", "APP") for number in range(6))
    switcher = AppSwitcher(apps)
    switcher.open(AppMode.HOME)
    for _ in range(moves):
        switcher.handle_input(EncoderEvent(delta=1))

    ctx = AppContext(publisher=NullPublisher(), request_redraw=lambda: None)
    frame = OledRenderer().render(apps[0], apps, switcher, ctx, now=0.0)
    colors = {color for _count, color in frame.image.getcolors(maxcolors=6144) or ()}
    assert COLOR_HIGHLIGHT in colors
