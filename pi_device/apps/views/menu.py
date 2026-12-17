from enum import StrEnum


class MenuAction(StrEnum):
    """What can be done in any menu drawn over an app."""

    CONFIRM = "confirm"
    SCROLL = "scroll"
    CLOSE = "close"
