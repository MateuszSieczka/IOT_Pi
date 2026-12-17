from typing import cast

import pytest
from pynput.keyboard import Controller, Key

from pc_daemon.plugins.base import ExecutionContext
from pc_daemon.plugins.keyboard import KeyboardPlugin
from pc_daemon.steps import ComboParams, KeyboardComboStep, KeyboardTapStep, TapParams

CTRL_TAB = KeyboardComboStep(params=ComboParams(keys=("ctrl", "tab")))


class RecordingController:
    """Keyboard that only remembers what happened to its keys."""

    def __init__(self) -> None:
        self.events: list[tuple[str, object]] = []
        self.is_broken = False

    def press(self, key: object) -> None:
        self.events.append(("press", key))

    def release(self, key: object) -> None:
        self.events.append(("release", key))

    def tap(self, key: object) -> None:
        if self.is_broken:
            raise OSError("no access to the keyboard")
        self.events.append(("tap", key))


@pytest.fixture
def keys() -> RecordingController:
    return RecordingController()


@pytest.fixture
def keyboard(keys: RecordingController) -> KeyboardPlugin:
    return KeyboardPlugin(cast(Controller, keys))


def test_combo_never_leaves_a_key_pressed(
    keyboard: KeyboardPlugin, keys: RecordingController
) -> None:
    held, released = ("press", Key.ctrl_l), ("release", Key.ctrl_l)
    keyboard.execute(CTRL_TAB, ExecutionContext("*"))
    assert keys.events == [held, ("tap", Key.tab), released]

    keys.events.clear()
    keys.is_broken = True
    with pytest.raises(OSError, match="no access"):
        keyboard.execute(CTRL_TAB, ExecutionContext("*"))
    assert keys.events == [held, released]


def test_every_click_of_the_encoder_counts(
    keyboard: KeyboardPlugin, keys: RecordingController
) -> None:
    step = KeyboardTapStep(params=TapParams(key="down"))
    keyboard.execute(step, ExecutionContext("*", delta=-3))
    assert keys.events == [("tap", Key.down)] * 3
