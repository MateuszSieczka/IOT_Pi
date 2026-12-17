from datetime import datetime

from pi_device.models import SpotifyPlay
from pi_device.storage import PiDatabase
from pi_device.storage.repositories import spotify_plays
from shared.protocol import EnvironmentPayload


class SpotifyPlayService:
    """Persists and queries Spotify listening history on Gizmo."""

    def __init__(self, database: PiDatabase) -> None:
        self._database = database

    def record(
        self,
        *,
        user_id: str,
        playlist_uri: str,
        playlist_name: str,
        environment: EnvironmentPayload,
        played_at: datetime | None = None,
    ) -> None:
        with self._database.transaction() as session:
            spotify_plays.record(
                session,
                user_id=user_id,
                playlist_uri=playlist_uri,
                playlist_name=playlist_name,
                environment=environment,
                played_at=played_at,
            )

    def list_recent(self, *, user_id: str, limit: int = 200) -> tuple[SpotifyPlay, ...]:
        with self._database.session() as session:
            return spotify_plays.list_recent(session, user_id=user_id, limit=limit)

    def delete_for_user(self, *, user_id: str) -> int:
        with self._database.transaction() as session:
            return spotify_plays.delete_for_user(session, user_id=user_id)
