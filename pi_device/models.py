from dataclasses import dataclass
from datetime import datetime

from shared.protocol import EnvironmentPayload


@dataclass(frozen=True, slots=True)
class SpotifyPlay:
    """Playlist that was listened to, with the surroundings at that time."""

    played_at: datetime
    playlist_uri: str
    playlist_name: str
    environment: EnvironmentPayload
