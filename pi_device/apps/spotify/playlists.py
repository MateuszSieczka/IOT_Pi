from pi_device.apps.spotify.controls import PLAYLISTS_CONTROLS, PlaylistsAction
from pi_device.apps.spotify.view import SpotifyActions, SpotifyReaction, SpotifyView
from pi_device.apps.views import Action, Back, GoHome, RotaryAction, react
from pi_device.spotify.models import (
    SpotifyPlaylist,
    SpotifyPlaylists,
    SpotifyPlayPlaylistCmd,
    SpotifyRefreshPlaylistsCmd,
)
from pi_device.ui.layout import Element, ListBox, ListRow, message
from pi_device.ui.selectable_list import SelectableList
from pi_device.ui.theme import COLOR_MUTED


class PlaylistsView(SpotifyView[PlaylistsAction]):
    """Playlists that suited similar conditions, followed by new ones for the mood."""

    def __init__(self) -> None:
        super().__init__(PlaylistsAction, PLAYLISTS_CONTROLS)
        self._content = SpotifyPlaylists()
        self._playlists: SelectableList[SpotifyPlaylist] = SelectableList(
            key=lambda item: item.uri
        )

    def update(self, playlists: SpotifyPlaylists) -> None:
        self._content = playlists
        self._playlists.replace_items(playlists.items)

    def on_open(self) -> None:
        self._playlists.select_top()

    def actions(self) -> SpotifyActions[PlaylistsAction]:
        return {
            PlaylistsAction.PLAY: Action(
                "Play", self._play_selected, enabled=not self._playlists.is_empty
            ),
            PlaylistsAction.BACK: Action("Back", react(navigate=Back())),
            PlaylistsAction.SCROLL: RotaryAction("Scroll", self._scroll),
            PlaylistsAction.REFRESH: Action(
                "Refresh", react(SpotifyRefreshPlaylistsCmd()), enabled=not self._content.loading
            ),
        }

    def _play_selected(self) -> SpotifyReaction:
        return SpotifyReaction(
            command=SpotifyPlayPlaylistCmd(self._playlists.selected.uri), navigate=GoHome()
        )

    def _scroll(self, movement: int) -> SpotifyReaction:
        self._playlists.move(movement)
        return SpotifyReaction()

    def compose(self) -> Element:
        if self._content.loading:
            return message("Playlists", "Loading...", COLOR_MUTED)
        if self._playlists.is_empty:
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
