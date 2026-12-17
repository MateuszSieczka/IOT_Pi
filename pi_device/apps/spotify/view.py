from enum import StrEnum
from typing import TypeAlias

from pi_device.apps.views import ActionT, Reaction, View
from shared.protocol import SpotifyCommand


class ViewId(StrEnum):
    LINK_ACCOUNT = "link_account"
    NO_DEVICE = "no_device"
    NOW_PLAYING = "now_playing"
    PLAYLISTS = "playlists"
    DEVICES = "devices"


SpotifyReaction: TypeAlias = Reaction[ViewId, SpotifyCommand]
SpotifyView: TypeAlias = View[ActionT, ViewId, SpotifyCommand]
