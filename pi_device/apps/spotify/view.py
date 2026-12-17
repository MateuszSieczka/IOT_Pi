from enum import StrEnum
from typing import Final, TypeAlias

from pi_device.apps.views import ActionT, Open, Reaction, View
from shared.protocol import SpotifyCommand, SpotifyOpenPlaylistsCmd


class ViewId(StrEnum):
    LINK_ACCOUNT = "link_account"
    NO_DEVICE = "no_device"
    NOW_PLAYING = "now_playing"
    PLAYLISTS = "playlists"
    DEVICES = "devices"


SpotifyReaction: TypeAlias = Reaction[ViewId, SpotifyCommand]
SpotifyView: TypeAlias = View[ActionT, ViewId, SpotifyCommand]

# Every way to the playlists tells the PC, which replaces old ones.
OPEN_PLAYLISTS: Final[SpotifyReaction] = Reaction(
    command=SpotifyOpenPlaylistsCmd(), navigate=Open(ViewId.PLAYLISTS)
)
