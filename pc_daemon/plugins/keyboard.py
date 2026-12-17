import threading
from typing import Final

from pynput.keyboard import Controller, Key, KeyCode

from pc_daemon.plugins.base import ActionPlugin, ExecutionContext
from pc_daemon.steps import (
    KeyboardComboStep,
    KeyboardStep,
    KeyboardTapStep,
    KeyboardTextStep,
    KeySpec,
    PluginName,
    SpecialKey,
)
from shared.completeness import require_all
from shared.protocol import FeedbackPayload

SPECIAL_KEYS: Final[dict[SpecialKey, Key]] = {
    SpecialKey.CTRL: Key.ctrl_l,
    SpecialKey.SHIFT: Key.shift_l,
    SpecialKey.ALT: Key.alt_l,
    SpecialKey.WIN: Key.cmd,
    SpecialKey.TAB: Key.tab,
    SpecialKey.ENTER: Key.enter,
    SpecialKey.ESC: Key.esc,
    SpecialKey.SPACE: Key.space,
    SpecialKey.BACKSPACE: Key.backspace,
    SpecialKey.DELETE: Key.delete,
    SpecialKey.UP: Key.up,
    SpecialKey.DOWN: Key.down,
    SpecialKey.LEFT: Key.left,
    SpecialKey.RIGHT: Key.right,
    SpecialKey.MEDIA_PLAY_PAUSE: Key.media_play_pause,
    SpecialKey.MEDIA_NEXT: Key.media_next,
    SpecialKey.MEDIA_PREVIOUS: Key.media_previous,
    SpecialKey.MEDIA_VOLUME_UP: Key.media_volume_up,
    SpecialKey.MEDIA_VOLUME_DOWN: Key.media_volume_down,
    SpecialKey.MEDIA_VOLUME_MUTE: Key.media_volume_mute,
    SpecialKey.F1: Key.f1,
    SpecialKey.F2: Key.f2,
    SpecialKey.F3: Key.f3,
    SpecialKey.F4: Key.f4,
    SpecialKey.F5: Key.f5,
    SpecialKey.F6: Key.f6,
    SpecialKey.F7: Key.f7,
    SpecialKey.F8: Key.f8,
    SpecialKey.F9: Key.f9,
    SpecialKey.F10: Key.f10,
    SpecialKey.F11: Key.f11,
    SpecialKey.F12: Key.f12,
}
require_all(SPECIAL_KEYS, SpecialKey, "keys of the keyboard library")


def resolve_key(key: KeySpec) -> Key | KeyCode:
    """Map a validated SpecialKey or single printable character to a pynput key object."""
    if isinstance(key, SpecialKey):
        return SPECIAL_KEYS[key]
    return KeyCode.from_char(key)


class KeyboardPlugin(ActionPlugin[KeyboardStep]):
    """Sends keyboard taps, key combos, and text input via pynput."""

    name = PluginName.KEYBOARD

    def __init__(self, controller: Controller | None = None) -> None:
        self._controller = controller or Controller()
        # Macros run on several threads, but there is one keyboard: without the lock a key of one
        # macro could be pressed together with Ctrl of another.
        self._lock = threading.Lock()

    def execute(self, step: KeyboardStep, ctx: ExecutionContext) -> FeedbackPayload | None:
        # Quick turns of the encoder come as one event with the number of clicks.
        times = abs(ctx.delta) if ctx.delta is not None else 1
        with self._lock:
            for _ in range(times):
                self._perform(step)
        return None

    def _perform(self, step: KeyboardStep) -> None:
        match step:
            case KeyboardTapStep(params=p):
                self._controller.tap(resolve_key(p.key))
            case KeyboardComboStep(params=p):
                self._press_combo([resolve_key(k) for k in p.keys])
            case KeyboardTextStep(params=p):
                self._controller.type(p.text)

    def _press_combo(self, keys: list[Key | KeyCode]) -> None:
        *modifiers, final_key = keys
        for mod in modifiers:
            self._controller.press(mod)
        # Release modifiers in reverse order inside finally so keys never stick.
        try:
            self._controller.tap(final_key)
        finally:
            for mod in reversed(modifiers):
                self._controller.release(mod)
