from datetime import UTC, datetime, timedelta
from typing import Final

import pytest

from pi_device.climate import Climate
from pi_device.spotify.discovery import (
    MoodDiscovery,
    MoodQueryRegistry,
    create_default_query_registry,
)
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
    SpotifyPlaylist(f"spotify:playlist:new-{index}", f"New {index}") for index in range(8)
)


def _item(uri: str, name: str) -> SpotifyPlaylist:
    return SpotifyPlaylist(uri, name)


def _play(
    uri: str, *, days_ago: float = 1.0, environment: EnvironmentPayload = RAINY, name: str = ""
) -> SpotifyPlay:
    return SpotifyPlay(NOW - timedelta(days=days_ago), uri, name or uri, environment)


def test_default_query_registry_covers_every_mood_and_validates_completeness() -> None:
    registry = create_default_query_registry()
    for mood in Mood:
        queries = registry(mood)
        assert len(queries) >= 2
        assert all(q.strip() for q in queries)

    incomplete = MoodQueryRegistry()
    incomplete.register(Mood.COZY, ("cozy acoustic",))
    with pytest.raises(ValueError, match="Missing discovery queries"):
        incomplete.require_all(Mood)

    with pytest.raises(ValueError, match="cannot be empty"):
        incomplete.register(Mood.FOCUS, ("   ",))


def test_playback_history_tracker_counts_active_play_across_pauses_and_emits_once() -> None:
    now = 100.0
    tracker = PlaybackHistoryTracker(min_duration_s=30.0)

    def observe(uri: str | None, name: str, *, is_playing: bool) -> CompletedPlaySession | None:
        return tracker.observe(uri, name, is_playing=is_playing, now=now)

    # Start playing playlist A
    assert observe("spotify:playlist:a", "Focus Mix", is_playing=True) is None

    # After 18s of play, user pauses for 2 minutes
    now = 118.0
    assert observe("spotify:playlist:a", "Focus Mix", is_playing=False) is None
    now = 238.0
    assert observe("spotify:playlist:a", "Focus Mix", is_playing=False) is None

    # Resume -> needs 12s more (not immediately recorded despite 138s wall clock)
    assert observe("spotify:playlist:a", "Focus Mix", is_playing=True) is None
    now = 249.0
    assert observe("spotify:playlist:a", "Focus Mix", is_playing=True) is None

    # Crosses 30s active playback -> emits exactly once
    now = 250.0
    session = observe("spotify:playlist:a", "Focus Mix", is_playing=True)
    assert session == CompletedPlaySession(
        playlist_uri="spotify:playlist:a",
        playlist_name="Focus Mix",
    )

    # Continuing playback does not duplicate
    now = 310.0
    assert observe("spotify:playlist:a", "Focus Mix", is_playing=True) is None

    # Rearming (the session could not be stored) emits it once more
    tracker.rearm()
    now = 312.0
    assert observe("spotify:playlist:a", "Focus Mix", is_playing=True) == session
    assert observe("spotify:playlist:a", "Focus Mix", is_playing=True) is None

    # Switching playlists resets timer cleanly
    now = 315.0
    assert observe("spotify:playlist:b", "Cozy Jazz", is_playing=True) is None
    now = 345.0
    assert observe("spotify:playlist:b", "Cozy Jazz", is_playing=True) == CompletedPlaySession(
        playlist_uri="spotify:playlist:b",
        playlist_name="Cozy Jazz",
    )

    # Leaving playlist context resets tracker so re-entering A later can record again
    assert observe(None, "", is_playing=False) is None
    now = 350.0
    assert observe("spotify:playlist:a", "Focus Mix", is_playing=True) is None
    now = 380.0
    assert observe("spotify:playlist:a", "Focus Mix", is_playing=True) == CompletedPlaySession(
        playlist_uri="spotify:playlist:a",
        playlist_name="Focus Mix",
    )


def test_mood_discovery_takes_queries_in_turn_and_starts_further_each_time() -> None:
    calls: list[tuple[str, int]] = []
    results = tuple(_item(f"spotify:playlist:{i}", f"Result {i}") for i in range(4))

    def fake_search(query: str, limit: int) -> list[SpotifyPlaylist]:
        calls.append((query, limit))
        return [*results, results[0]]

    queries = create_default_query_registry()
    discovery = MoodDiscovery(query_resolver=queries, search_limit=8)

    # Duplicates are dropped
    assert discovery.find(Mood.FOCUS, fake_search) == results
    assert discovery.find(Mood.FOCUS, fake_search) == (*results[1:], results[0])
    # Each mood has its own turn
    assert discovery.find(Mood.NIGHT, fake_search) == results
    assert calls == [
        (queries(Mood.FOCUS)[0], 8),
        (queries(Mood.FOCUS)[1], 8),
        (queries(Mood.NIGHT)[0], 8),
    ]
    assert discovery.find(Mood.COZY, lambda _query, _limit: ()) == ()


def test_without_history_everything_is_new() -> None:
    playlists = recommend_playlists(Climate(RAINY, Mood.COZY), (), FOUND, now=NOW)
    assert (playlists.mood, playlists.learned) == (Mood.COZY, ())
    assert playlists.items == playlists.discovered == FOUND[:6]


def test_learned_playlists_fit_the_surroundings_and_leave_place_for_new_ones() -> None:
    favourite = [_play("often", days_ago=day, name=f"Name {day}") for day in (1.0, 2.0, 3.0)]
    known_again = SpotifyPlaylist("once", "Once")
    plays = [
        *favourite,
        _play("once"),
        _play("summer", environment=SUMMER),
        _play("evening", days_ago=0.5),
    ]
    playlists = recommend_playlists(
        Climate(RAINY, Mood.COZY), plays, (known_again, *FOUND), now=NOW
    )
    assert [p.uri for p in playlists.learned][:2] == ["often", "once"]
    assert "summer" not in [p.uri for p in playlists.learned]
    # The name seen last is the one that is shown
    assert playlists.learned[0].name == "Name 1.0"
    assert known_again not in playlists.discovered
    assert len(playlists.items) == 6

    many = [_play(f"known-{index}") for index in range(9)]
    crowded = recommend_playlists(Climate(RAINY, Mood.COZY), many, FOUND, now=NOW)
    assert (len(crowded.learned), crowded.discovered) == (4, FOUND[:2])
