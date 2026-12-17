from pi_device.apps.spotify.controls import PLAYLISTS_CONTROLS, PlaylistsAction
from pi_device.apps.spotify.view import SpotifyReaction, SpotifyView
from pi_device.apps.views import Back, GoHome
from pi_device.ui.layout import Element, ListBox, ListRow, message
from pi_device.ui.selectable_list import SelectableList
from pi_device.ui.theme import COLOR_MUTED
from shared.protocol import (
    SpotifyPlaylistItem,
    SpotifyPlaylistsPayload,
    SpotifyPlayPlaylistCmd,
)


class PlaylistsView(SpotifyView[PlaylistsAction]):
    """Playlists that suited similar conditions, followed by new ones for the mood."""

    def __init__(self) -> None:
        super().__init__(PlaylistsAction, PLAYLISTS_CONTROLS)
        self._content = SpotifyPlaylistsPayload()
        self._playlists: SelectableList[SpotifyPlaylistItem] = SelectableList(
            key=lambda item: item.uri
        )

    def update(self, playlists: SpotifyPlaylistsPayload) -> None:
        self._content = playlists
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
            case PlaylistsAction.BACK:
                return SpotifyReaction(navigate=Back())

    def _play_selected(self) -> SpotifyReaction:
        selected = self._playlists.selected
        if selected is None:
            return SpotifyReaction()
        return SpotifyReaction(
            command=SpotifyPlayPlaylistCmd(playlist_uri=selected.uri), navigate=GoHome()
        )

    def label(self, action: PlaylistsAction) -> str:
        match action:
            case PlaylistsAction.SCROLL:
                return "Scroll"
            case PlaylistsAction.PLAY:
                return "Play" if self._playlists.selected is not None else ""
            case PlaylistsAction.BACK:
                return "Back"

    def compose(self) -> Element:
        if self._content.loading:
            return message("Playlists", "Loading...", COLOR_MUTED)
        if self._playlists.selected is None:
            return message("No playlists", "Try again later", COLOR_MUTED)
        return ListBox(
            title=self._section_title(),
            rows=tuple(ListRow(item.name) for item in self._playlists.items),
            selected_index=self._playlists.selected_index,
        )

    def _section_title(self) -> str:
        """Return what the selected playlist is: one known from the past or a new one."""
        if self._playlists.selected_index < len(self._content.learned):
            return "For you"
        mood = self._content.mood
        return f"{mood.value.capitalize()} picks" if mood is not None else "New picks"
