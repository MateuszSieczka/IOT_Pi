from pi_device.apps.placeholder import PlaceholderApp
from pi_device.apps.registry import create_default_registry
from pi_device.input_events import EncoderEvent
from pi_device.shell import AppSwitcher
from pi_device.ui.icons import Icon
from pi_device.ui.layout import Align, Carousel, Column, Overflow, Text, Tile
from shared.protocol import AppMode


def test_menu_shows_every_app_and_follows_the_encoder() -> None:
    apps = (
        PlaceholderApp(AppMode.HOME, "Home", "HOME", icon=Icon.HOME, accent=(1, 2, 3)),
        PlaceholderApp(AppMode.POMODORO, "Pomodoro", "POMO", accent=(4, 5, 6)),
    )
    tiles = (Tile("H", (1, 2, 3), Icon.HOME), Tile("P", (4, 5, 6)))

    def menu(selected: int, name: str) -> Column:
        label = Text(name, overflow=Overflow.SCROLL, align=Align.CENTER)
        return Column((Carousel(tiles, selected), label), top=0, bottom=2)

    switcher = AppSwitcher(apps)
    switcher.open(AppMode.POMODORO)
    assert switcher.compose() == menu(1, "Pomodoro")
    switcher.handle_input(EncoderEvent(delta=1))
    assert switcher.compose() == menu(0, "Home")


def test_bundled_apps_have_distinct_icons() -> None:
    icons = [app.icon for app in create_default_registry().all()]
    assert None not in icons
    assert len(set(icons)) == len(icons)
