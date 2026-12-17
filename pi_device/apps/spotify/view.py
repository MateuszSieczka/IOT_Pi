from enum import StrEnum
from typing import Final, TypeAlias

from pi_device.apps.views import ActionT, Open, Reaction, View
from pi_device.spotify.models import SpotifyCommand, SpotifyOpenPlaylistsCmd


class ViewId(StrEnum):
    CONNECTING = "connecting"
    OFFLINE = "offline"
    LINK_ACCOUNT = "link_account"
    NO_DEVICE = "no_device"
    NOW_PLAYING = "now_playing"
    PLAYLISTS = "playlists"
    DEVICES = "devices"


SpotifyReaction: TypeAlias = Reaction[ViewId, SpotifyCommand]
SpotifyView: TypeAlias = View[ActionT, ViewId, SpotifyCommand]

# Every way to the playlists lets the player replace old ones.
OPEN_PLAYLISTS: Final[SpotifyReaction] = Reaction(
    command=SpotifyOpenPlaylistsCmd(), navigate=Open(ViewId.PLAYLISTS)
)
