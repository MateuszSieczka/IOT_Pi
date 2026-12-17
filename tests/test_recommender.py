from datetime import UTC, datetime, timedelta
from typing import Final

from pi_device.climate import Climate
from pi_device.spotify.discovery import MoodDiscovery
from pi_device.spotify.listening import CompletedPlaySession, PlaybackHistoryTracker
from pi_device.spotify.models import SpotifyPlaylist
from pi_device.spotify.recommender import recommend_playlists
from pi_device.storage import SpotifyPlay
from shared.protocol import EnvironmentPayload, Mood

NOW: Final[datetime] = datetime(2026, 12, 16, 10, 0, tzinfo=UTC)
RAINY: Final[EnvironmentPayload] = EnvironmentPayload(
    temperature_c=17.5, pressure_hpa=996.0, humidity_pct=70.0
)
SUMMER: Final[EnvironmentPayload] = EnvironmentPayload(
    temperature_c=29.0, pressure_hpa=1028.0, humidity_pct=30.0
)
FOUND: Final[tuple[SpotifyPlaylist, ...]] = tuple(
    SpotifyPlaylist(f"new-{index}", f"New {index}") for index in range(8)
)


def _play(
    uri: str, *, days_ago: float = 1.0, environment: EnvironmentPayload = RAINY, name: str = ""
) -> SpotifyPlay:
    return SpotifyPlay(NOW - timedelta(days=days_ago), uri, name or uri, environment)


def test_only_time_spent_playing_counts_and_each_session_counts_once() -> None:
    tracker = PlaybackHistoryTracker(min_duration_s=30.0)

    def observe(uri: str | None, *, at: float, is_playing: bool = True) -> str | None:
        session = tracker.observe(uri, "Mix", is_playing=is_playing, now=at)
        assert session is None or session == CompletedPlaySession(uri or "", "Mix")
        return session.playlist_uri if session is not None else None

    # 18 s of playing, a pause, then 12 s more
    assert observe("a", at=100.0) is None
    assert observe("a", at=118.0, is_playing=False) is None
    assert observe("a", at=238.0) is None
    assert observe("a", at=249.0) is None
    assert observe("a", at=250.0) == "a"
    assert observe("a", at=310.0) is None

    # A session that could not be stored is given out again
    tracker.rearm()
    assert observe("a", at=312.0) == "a"

    # Another playlist, or none, starts counting anew
    assert observe("b", at=315.0) is None
    assert observe("b", at=345.0) == "b"
    assert observe(None, at=346.0) is None
    assert observe("b", at=350.0) is None
    assert observe("b", at=380.0) == "b"


def test_discovery_takes_queries_in_turn_and_starts_further_each_time() -> None:
    queries: list[str] = []
    results = FOUND[:4]

    def search(query: str, _limit: int) -> list[SpotifyPlaylist]:
        queries.append(query)
        return [*results, results[0]]

    discovery = MoodDiscovery()
    # Duplicates are dropped
    assert discovery.find(Mood.FOCUS, search) == results
    assert discovery.find(Mood.FOCUS, search) == (*results[1:], results[0])
    # Each mood has its own turn
    assert discovery.find(Mood.NIGHT, search) == results
    assert len(set(queries)) == 3
    assert discovery.find(Mood.COZY, lambda _query, _limit: ()) == ()


def test_learned_playlists_fit_the_surroundings_and_leave_place_for_new_ones() -> None:
    climate = Climate(RAINY, Mood.COZY)
    known_again = SpotifyPlaylist("once", "Once")
    plays = [
        *(_play("often", days_ago=day, name=f"Name {day}") for day in (1.0, 2.0, 3.0)),
        _play("once"),
        _play("long ago", days_ago=200.0),
        _play("summer", environment=SUMMER),
    ]
    playlists = recommend_playlists(climate, plays, (known_again, *FOUND), now=NOW)
    assert playlists.mood == Mood.COZY
    assert [p.uri for p in playlists.learned] == ["often", "once", "long ago"]
    # The name seen last is the one that is shown
    assert playlists.learned[0].name == "Name 1.0"
    assert playlists.discovered == FOUND[:3]

    many = [_play(f"known-{index}") for index in range(9)]
    crowded = recommend_playlists(climate, many, FOUND, now=NOW)
    assert (len(crowded.learned), crowded.discovered) == (4, FOUND[:2])
