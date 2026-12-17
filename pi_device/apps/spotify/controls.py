"""Actions of Spotify views and the inputs that trigger them by default."""

from enum import StrEnum
from typing import Final

from pi_device.apps.views import Controls
from shared.controls import MappingSlot


class NowPlayingAction(StrEnum):
    PLAY_PAUSE = "play_pause"
    NEXT = "next"
    PREVIOUS = "previous"
    CHANGE_VOLUME = "change_volume"
    OPEN_PLAYLISTS = "open_playlists"


class PlaylistsAction(StrEnum):
    SCROLL = "scroll"
    PLAY = "play"
    REFRESH = "refresh"
    OPEN_DEVICES = "open_devices"
    BACK = "back"


class DevicesAction(StrEnum):
    SCROLL = "scroll"
    SELECT = "select"
    BACK = "back"


class SetupAction(StrEnum):
    CONTINUE = "continue"
    OPEN_PLAYLISTS = "open_playlists"


NOW_PLAYING_CONTROLS: Final[Controls[NowPlayingAction]] = {
    MappingSlot.ENCODER_ROTATE: NowPlayingAction.CHANGE_VOLUME,
    MappingSlot.GREEN_SHORT: NowPlayingAction.PLAY_PAUSE,
    MappingSlot.GREEN_DOUBLE: NowPlayingAction.NEXT,
    MappingSlot.RED_SHORT: NowPlayingAction.OPEN_PLAYLISTS,
    MappingSlot.RED_DOUBLE: NowPlayingAction.PREVIOUS,
}

PLAYLISTS_CONTROLS: Final[Controls[PlaylistsAction]] = {
    MappingSlot.ENCODER_ROTATE: PlaylistsAction.SCROLL,
    MappingSlot.GREEN_SHORT: PlaylistsAction.PLAY,
    MappingSlot.GREEN_DOUBLE: PlaylistsAction.PLAY,
    MappingSlot.GREEN_LONG: PlaylistsAction.REFRESH,
    MappingSlot.RED_SHORT: PlaylistsAction.BACK,
    MappingSlot.RED_DOUBLE: PlaylistsAction.OPEN_DEVICES,
}

DEVICES_CONTROLS: Final[Controls[DevicesAction]] = {
    MappingSlot.ENCODER_ROTATE: DevicesAction.SCROLL,
    MappingSlot.GREEN_SHORT: DevicesAction.SELECT,
    MappingSlot.GREEN_DOUBLE: DevicesAction.SELECT,
    MappingSlot.RED_SHORT: DevicesAction.BACK,
    MappingSlot.RED_DOUBLE: DevicesAction.BACK,
}

# Setup controls must stay fixed: rebinding them could lock the user out of logging in.
LINK_ACCOUNT_CONTROLS: Final[Controls[SetupAction]] = {
    MappingSlot.GREEN_SHORT: SetupAction.CONTINUE,
}

NO_DEVICE_CONTROLS: Final[Controls[SetupAction]] = {
    MappingSlot.GREEN_SHORT: SetupAction.CONTINUE,
    MappingSlot.RED_SHORT: SetupAction.OPEN_PLAYLISTS,
}
