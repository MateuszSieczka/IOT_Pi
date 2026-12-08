from typing import Any

from pynput.keyboard import Controller, Key, KeyCode

from pc_daemon.models import KeyboardAction, PluginName
from pc_daemon.plugins.base import ActionPlugin, ExecutionContext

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
    normalized = name.lower()
    if normalized in SPECIAL_KEYS:
        return SPECIAL_KEYS[normalized]
    if len(name) == 1:
        return KeyCode.from_char(name)
    raise ValueError(f"Unsupported key: {name!r}")


class KeyboardPlugin(ActionPlugin):
    name = PluginName.KEYBOARD.value

    def __init__(self, controller: Controller | None = None) -> None:
        self._controller = controller or Controller()

    def execute(self, action: str, params: dict[str, Any], ctx: ExecutionContext) -> str | None:
        match KeyboardAction(action):
            case KeyboardAction.TAP:
                key = resolve_key(str(params["key"]))
                self._controller.tap(key)
                return None
            case KeyboardAction.COMBO:
                keys = [resolve_key(str(k)) for k in params["keys"]]
                self._press_combo(keys)
                return None
            case KeyboardAction.TEXT:
                self._controller.type(str(params["text"]))
                return None

    def _press_combo(self, keys: list[Key | KeyCode]) -> None:
        if not keys:
            return
        *modifiers, final_key = keys
        for mod in modifiers:
            self._controller.press(mod)
        try:
            self._controller.tap(final_key)
        finally:
            for mod in reversed(modifiers):
                self._controller.release(mod)

    def close(self) -> None:
        pass
