from pynput.keyboard import Controller, Key, KeyCode

from pc_daemon.plugins.base import ActionPlugin, ExecutionContext
from pc_daemon.steps import (
    KeyboardComboStep,
    KeyboardStep,
    KeyboardTapStep,
    KeyboardTextStep,
    PluginName,
)
from shared.protocol import FeedbackPayload

SPECIAL_KEYS: dict[str, Key] = {
    "ctrl": Key.ctrl_l,
    "shift": Key.shift_l,
    "alt": Key.alt_l,
    "win": Key.cmd,
    "tab": Key.tab,
    "enter": Key.enter,
    "esc": Key.esc,
    "space": Key.space,
    "backspace": Key.backspace,
    "delete": Key.delete,
    "up": Key.up,
    "down": Key.down,
    "left": Key.left,
    "right": Key.right,
    "media_play_pause": Key.media_play_pause,
    "media_next": Key.media_next,
    "media_previous": Key.media_previous,
    "media_volume_up": Key.media_volume_up,
    "media_volume_down": Key.media_volume_down,
    "media_volume_mute": Key.media_volume_mute,
    **{f"f{i}": getattr(Key, f"f{i}") for i in range(1, 13)},
}


def resolve_key(name: str) -> Key | KeyCode:
    """Map a normalized key name or single character to a pynput key object."""
    normalized = name.lower()
    if normalized in SPECIAL_KEYS:
        return SPECIAL_KEYS[normalized]
    if len(name) == 1:
        return KeyCode.from_char(name)
    raise ValueError(f"Unsupported key: {name!r}")


class KeyboardPlugin(ActionPlugin[KeyboardStep]):
    """Sends keyboard taps, key combos, and text input via pynput."""

    name = PluginName.KEYBOARD

    def __init__(self, controller: Controller | None = None) -> None:
        self._controller = controller or Controller()

    def execute(self, step: KeyboardStep, ctx: ExecutionContext) -> FeedbackPayload | None:
        match step:
            case KeyboardTapStep(params=p):
                self._controller.tap(resolve_key(p.key))
                return None
            case KeyboardComboStep(params=p):
                self._press_combo([resolve_key(k) for k in p.keys])
                return None
            case KeyboardTextStep(params=p):
                self._controller.type(p.text)
                return None

    def _press_combo(self, keys: list[Key | KeyCode]) -> None:
        if not keys:
            return
        *modifiers, final_key = keys
        for mod in modifiers:
            self._controller.press(mod)
        # Release modifiers in reverse order inside finally so keys never stick.
        try:
            self._controller.tap(final_key)
        finally:
            for mod in reversed(modifiers):
                self._controller.release(mod)
