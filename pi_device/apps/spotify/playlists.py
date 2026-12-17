from collections.abc import Mapping
from typing import Final

from pi_device.apps.spotify.controls import PLAYLISTS_CONTROLS, PlaylistsAction
from pi_device.apps.spotify.view import SpotifyReaction, SpotifyView, ViewId
from pi_device.apps.views import Back, GoHome, Open
from pi_device.ui.layout import Element, ListBox, ListRow, message
from pi_device.ui.selectable_list import SelectableList
from pi_device.ui.theme import COLOR_MUTED
from shared.protocol import (
    SpotifyMood,
    SpotifyPlaylistItem,
    SpotifyPlaylistSource,
    SpotifyPlaylistsPayload,
    SpotifyPlayPlaylistCmd,
    SpotifyRefreshCmd,
)

_SOURCE_TITLES: Final[Mapping[SpotifyPlaylistSource, str]] = {
    SpotifyPlaylistSource.LEARNED: "For you",
    SpotifyPlaylistSource.DISCOVERED: "Discover",
    SpotifyPlaylistSource.USER: "My playlists",
}


class PlaylistsView(SpotifyView[PlaylistsAction]):
    """Mood recommendations followed by the user's own playlists."""

    def __init__(self) -> None:
        super().__init__(PLAYLISTS_CONTROLS)
        self._mood: SpotifyMood | None = None
        self._playlists: SelectableList[SpotifyPlaylistItem] = SelectableList(
            key=lambda item: item.uri
        )

    def update(self, playlists: SpotifyPlaylistsPayload) -> None:
        self._mood = playlists.mood
        self._playlists.replace_items(playlists.items)

    def on_open(self) -> None:
        self._playlists.select_top()

    def perform(self, action: PlaylistsAction, delta: int) -> SpotifyReaction:
        match action:
            case PlaylistsAction.SCROLL:
                self._playlists.move(delta)
                return SpotifyReaction()
            case PlaylistsAction.PLAY:
                return self._play_selected()
            case PlaylistsAction.REFRESH:
                return SpotifyReaction(command=SpotifyRefreshCmd())
            case PlaylistsAction.OPEN_DEVICES:
                return SpotifyReaction(navigate=Open(ViewId.DEVICES))
            case PlaylistsAction.BACK:
                return SpotifyReaction(navigate=Back())

    def _play_selected(self) -> SpotifyReaction:
        selected = self._playlists.selected
        if selected is None:
            return SpotifyReaction(command=SpotifyRefreshCmd())
        return SpotifyReaction(
            command=SpotifyPlayPlaylistCmd(playlist_uri=selected.uri), navigate=GoHome()
        )

    def label(self, action: PlaylistsAction) -> str:
        match action:
            case PlaylistsAction.SCROLL:
                return "Scroll"
            case PlaylistsAction.PLAY:
                return "Play" if self._playlists.selected is not None else "Refresh"
            case PlaylistsAction.REFRESH:
                return "Refresh"
            case PlaylistsAction.OPEN_DEVICES:
                return "Devices"
            case PlaylistsAction.BACK:
                return "Back"

    def compose(self) -> Element:
        selected = self._playlists.selected
        if selected is None:
            return message("No playlists", "Try refreshing", COLOR_MUTED)
        return ListBox(
            title=self._title(selected.source),
            rows=tuple(ListRow(item.name) for item in self._playlists.items),
            selected_index=self._playlists.selected_index,
        )

    def _title(self, source: SpotifyPlaylistSource) -> str:
        if source == SpotifyPlaylistSource.DISCOVERED and self._mood is not None:
            return f"{self._mood.value.capitalize()} picks"
        return _SOURCE_TITLES[source]
