"""Names of physical inputs, shared by PC macros and Pi views."""

from enum import StrEnum
from typing import Final

from shared.protocol import ButtonControl, ButtonGesture


class MappingSlot(StrEnum):
    """Physical input slots supported by Gizmo hardware."""

    GREEN_SHORT = "green:short"
    GREEN_LONG = "green:long"
    GREEN_DOUBLE = "green:double"
    RED_SHORT = "red:short"
    RED_LONG = "red:long"
    RED_DOUBLE = "red:double"
    ENCODER_ROTATE = "encoder:rotate"
    ENCODER_ROTATE_CW = "encoder:rotate_cw"
    ENCODER_ROTATE_CCW = "encoder:rotate_ccw"

    @classmethod
    def from_button(cls, button: ButtonControl, gesture: ButtonGesture) -> "MappingSlot":
        return _BUTTON_TO_SLOT[(button, gesture)]

    @classmethod
    def from_rotation(cls, delta: int) -> tuple["MappingSlot", "MappingSlot"]:
        """Return slots to look up for an encoder turn; the direction wins over plain rotation."""
        directional = cls.ENCODER_ROTATE_CW if delta > 0 else cls.ENCODER_ROTATE_CCW
        return directional, cls.ENCODER_ROTATE


_BUTTON_TO_SLOT: Final[dict[tuple[ButtonControl, ButtonGesture], MappingSlot]] = {
    (ButtonControl.GREEN, ButtonGesture.SHORT): MappingSlot.GREEN_SHORT,
    (ButtonControl.GREEN, ButtonGesture.LONG): MappingSlot.GREEN_LONG,
    (ButtonControl.GREEN, ButtonGesture.DOUBLE): MappingSlot.GREEN_DOUBLE,
    (ButtonControl.RED, ButtonGesture.SHORT): MappingSlot.RED_SHORT,
    (ButtonControl.RED, ButtonGesture.LONG): MappingSlot.RED_LONG,
    (ButtonControl.RED, ButtonGesture.DOUBLE): MappingSlot.RED_DOUBLE,
}

# System-reserved slots (currently App Switcher shortcut). Kept separate from MappingSlot
# so changing the menu shortcut is a runtime policy change, not a schema/enum migration.
APP_MENU_SLOT: Final[MappingSlot] = MappingSlot.RED_LONG
RESERVED_SYSTEM_SLOTS: Final[frozenset[MappingSlot]] = frozenset({APP_MENU_SLOT})

# The first bound slot provides the label shown for a control on the OLED.
GREEN_HINT_SLOTS: Final[tuple[MappingSlot, ...]] = (
    MappingSlot.GREEN_SHORT,
    MappingSlot.GREEN_LONG,
    MappingSlot.GREEN_DOUBLE,
)
RED_HINT_SLOTS: Final[tuple[MappingSlot, ...]] = (
    MappingSlot.RED_SHORT,
    MappingSlot.RED_LONG,
    MappingSlot.RED_DOUBLE,
)
ENCODER_HINT_SLOTS: Final[tuple[MappingSlot, ...]] = (
    MappingSlot.ENCODER_ROTATE,
    MappingSlot.ENCODER_ROTATE_CW,
    MappingSlot.ENCODER_ROTATE_CCW,
)
