import logging
import os
import threading
import time
from pathlib import Path

import spotipy
from spotipy.oauth2 import SpotifyPKCE
from spotipy.cache_handler import CacheFileHandler

from shared.protocol import FeedbackPayload
from shared.spotify_sensor import CardTemperature


logger = logging.getLogger(__name__)


class SpotifyPlayer:

    def __init__(self, on_feedback):
        self._on_feedback = on_feedback
        self._spotify = None
        self._lock = threading.Lock()

    def _connect(self):
        if self._spotify is None:
            cache = Path.home() / ".gizmo" / "spotify-token.json"
            cache.parent.mkdir(parents=True, exist_ok=True)

            auth = SpotifyPKCE(
                client_id=os.environ["SPOTIPY_CLIENT_ID"],
                redirect_uri="http://127.0.0.1:8888/callback",
                scope=(
                    "user-read-playback-state "
                    "user-modify-playback-state"
                ),
                cache_handler=CacheFileHandler(
                    cache_path=str(cache)
                ),
            )

            self._spotify = spotipy.Spotify(
                auth_manager=auth,
                requests_timeout=8,
            )

        return self._spotify

    def on_sample(self, sample: CardTemperature):
        if sample.uid.upper() != os.getenv(
            "SPOTIFY_CARD_UID", ""
        ).upper():
            return

        if not self._lock.acquire(blocking=False):
            return

        threading.Thread(
            target=self._play,
            args=(sample,),
            daemon=True,
        ).start()

    def _play(self, sample: CardTemperature):
        try:
            spotify = self._connect()

            if sample.temperature_c < 22:
                playlist = os.environ["PLAYLIST_COOL"]
            else:
                playlist = os.environ["PLAYLIST_WARM"]

            logger.info(
                "Temperature: %.2f C, playlist: %s",
                sample.temperature_c,
                playlist,
            )

            state = spotify.current_playback() or {}
            context = state.get("context") or {}

            if (
                context.get("uri") != playlist
                or not state.get("is_playing")
            ):
                spotify.start_playback(context_uri=playlist)

            for _ in range(6):
                state = spotify.current_playback() or {}
                track = state.get("item") or {}
                context = state.get("context") or {}

                if (
                    track.get("name")
                    and state.get("is_playing")
                    and context.get("uri") == playlist
                ):
                    self._on_feedback(
                        FeedbackPayload(
                            text=track["name"],
                            ok=True,
                            duration_ms=5000,
                        )
                    )
                    return

                time.sleep(0.5)

            self._on_feedback(
                FeedbackPayload(text="Spotify: waiting")
            )

        except Exception:
            logger.exception("Spotify error")

            self._on_feedback(
                FeedbackPayload(
                    text="Spotify error",
                    ok=False,
                )
            )

        finally:
            self._lock.release()
