from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from pc_daemon.models import SpotifyPlayEvent
from pc_daemon.spotify import (
    CompletedPlaySession,
    DiscoveryCache,
    MoodQueryRegistry,
    PlaybackHistoryTracker,
    PlaylistRecommender,
    create_default_query_registry,
    rank_learned_playlists,
)
from pc_daemon.storage import Database, list_spotify_play_history, record_spotify_play
from shared.protocol import (
    EnvironmentPayload,
    SpotifyMood,
    SpotifyPlaylistItem,
    SpotifyPlaylistSource,
)


def _item(uri: str, name: str, source: SpotifyPlaylistSource = SpotifyPlaylistSource.DISCOVERED) -> SpotifyPlaylistItem:
    return SpotifyPlaylistItem(uri=uri, name=name, source=source)


def test_default_query_registry_covers_every_mood_and_validates_completeness() -> None:
    registry = create_default_query_registry()
    for mood in SpotifyMood:
        queries = registry(mood)
        assert len(queries) >= 2
        assert all(q.strip() for q in queries)

    incomplete = MoodQueryRegistry()
    incomplete.register(SpotifyMood.COZY, ("cozy acoustic",))
    with pytest.raises(ValueError, match="Missing discovery queries"):
        incomplete.require_all(SpotifyMood)

    with pytest.raises(ValueError, match="cannot be empty"):
        incomplete.register(SpotifyMood.FOCUS, ("   ",))


def test_playback_history_tracker_counts_active_play_across_pauses_and_emits_once() -> None:
    now = 100.0
    tracker = PlaybackHistoryTracker(min_duration_s=30.0, clock=lambda: now)

    # Start playing playlist A
    assert tracker.observe("spotify:playlist:a", "Focus Mix", is_playing=True) is None

    # After 18s of play, user pauses for 2 minutes
    now = 118.0
    assert tracker.observe("spotify:playlist:a", "Focus Mix", is_playing=False) is None
    now = 238.0
    assert tracker.observe("spotify:playlist:a", "Focus Mix", is_playing=False) is None

    # Resume -> needs 12s more (not immediately recorded despite 138s wall clock)
    assert tracker.observe("spotify:playlist:a", "Focus Mix", is_playing=True) is None
    now = 249.0
    assert tracker.observe("spotify:playlist:a", "Focus Mix", is_playing=True) is None

    # Crosses 30s active playback -> emits exactly once
    now = 250.0
    session = tracker.observe("spotify:playlist:a", "Focus Mix", is_playing=True)
    assert session == CompletedPlaySession(
        playlist_uri="spotify:playlist:a",
        playlist_name="Focus Mix",
    )

    # Continuing playback does not duplicate
    now = 310.0
    assert tracker.observe("spotify:playlist:a", "Focus Mix", is_playing=True) is None

    # Rearming (the session could not be stored) emits it once more
    tracker.rearm()
    now = 312.0
    assert tracker.observe("spotify:playlist:a", "Focus Mix", is_playing=True) == session
    assert tracker.observe("spotify:playlist:a", "Focus Mix", is_playing=True) is None

    # Switching playlists resets timer cleanly
    now = 315.0
    assert tracker.observe("spotify:playlist:b", "Cozy Jazz", is_playing=True) is None
    now = 345.0
    assert tracker.observe("spotify:playlist:b", "Cozy Jazz", is_playing=True) == CompletedPlaySession(
        playlist_uri="spotify:playlist:b",
        playlist_name="Cozy Jazz",
    )

    # Leaving playlist context resets tracker so re-entering A later can record again
    assert tracker.observe(None, "", is_playing=False) is None
    now = 350.0
    assert tracker.observe("spotify:playlist:a", "Focus Mix", is_playing=True) is None
    now = 380.0
    assert tracker.observe("spotify:playlist:a", "Focus Mix", is_playing=True) == CompletedPlaySession(
        playlist_uri="spotify:playlist:a",
        playlist_name="Focus Mix",
    )


def test_rank_learned_playlists_prefers_similar_conditions_profile_and_filters_mismatches() -> None:
    now = datetime(2026, 12, 16, 10, 0, tzinfo=UTC)
    current_env = EnvironmentPayload(temperature_c=17.5, pressure_hpa=996.0, humidity_pct=70.0)

    history = (
        # Repeated match for cool/low-pressure morning on active profile 2
        SpotifyPlayEvent(
            id=1,
            played_at=now - timedelta(days=2),
            profile_id=2,
            spotify_user_id="user-1",
            playlist_uri="spotify:playlist:cozy",
            playlist_name="Cozy Rain",
            temperature_c=17.0,
            pressure_hpa=998.0,
            humidity_pct=68.0,
        ),
        SpotifyPlayEvent(
            id=2,
            played_at=now - timedelta(days=1),
            profile_id=2,
            spotify_user_id="user-1",
            playlist_uri="spotify:playlist:cozy",
            playlist_name="Cozy Rain (Updated)",
            temperature_c=18.0,
            pressure_hpa=995.0,
            humidity_pct=72.0,
        ),
        # Moderate match on another profile
        SpotifyPlayEvent(
            id=3,
            played_at=now - timedelta(days=1),
            profile_id=1,
            spotify_user_id="user-1",
            playlist_uri="spotify:playlist:mild",
            playlist_name="Mild Indie",
            temperature_c=20.0,
            pressure_hpa=1008.0,
            humidity_pct=55.0,
        ),
        # Total mismatch (hot dry summer evening) -> filtered out by min_similarity
        SpotifyPlayEvent(
            id=4,
            played_at=now - timedelta(days=1, hours=12),
            profile_id=2,
            spotify_user_id="user-1",
            playlist_uri="spotify:playlist:summer",
            playlist_name="Summer Party",
            temperature_c=29.0,
            pressure_hpa=1028.0,
            humidity_pct=30.0,
        ),
    )

    ranked = rank_learned_playlists(history, current_env, now=now, profile_id=2, limit=4)
    assert [p.uri for p in ranked] == ["spotify:playlist:cozy", "spotify:playlist:mild"]
    # Uses most recent playlist name for the URI
    assert ranked[0].name == "Cozy Rain (Updated)"
    assert all(p.source == SpotifyPlaylistSource.LEARNED for p in ranked)


def test_discovery_cache_caches_within_ttl_and_rotates_queries_on_expiry() -> None:
    now = 0.0
    calls: list[tuple[str, int]] = []

    def fake_search(query: str, limit: int) -> list[SpotifyPlaylistItem]:
        calls.append((query, limit))
        return [
            _item(f"spotify:playlist:{len(calls)}-1", f"Result {len(calls)}"),
            _item(f"spotify:playlist:{len(calls)}-1", "Duplicate URI ignored"),
        ]

    default_queries = create_default_query_registry()
    cache = DiscoveryCache(query_resolver=default_queries, ttl_s=1800.0, search_limit=8, clock=lambda: now)

    first = cache.get_or_fetch(SpotifyMood.FOCUS, fake_search)
    assert len(first) == 1
    assert calls == [(default_queries(SpotifyMood.FOCUS)[0], 8)]

    # Within TTL -> cache hit, no extra API call
    now = 1799.0
    assert cache.get_or_fetch(SpotifyMood.FOCUS, fake_search) == first
    assert len(calls) == 1

    # After TTL -> refreshes with the next query in rotation
    now = 1800.0
    second = cache.get_or_fetch(SpotifyMood.FOCUS, fake_search)
    assert second != first
    assert calls[1] == (default_queries(SpotifyMood.FOCUS)[1], 8)

    # Manual invalidation forces immediate refresh with third query
    cache.invalidate(SpotifyMood.FOCUS)
    cache.get_or_fetch(SpotifyMood.FOCUS, fake_search)
    assert calls[2] == (default_queries(SpotifyMood.FOCUS)[2], 8)

    # Custom QueryResolver plugs into DiscoveryCache without touching cache logic
    custom_cache = DiscoveryCache(query_resolver=lambda m: (f"custom {m.value}",), clock=lambda: now)
    custom_cache.get_or_fetch(SpotifyMood.NIGHT, fake_search)
    assert calls[-1] == ("custom night", 10)


def test_recommender_cold_start_mix_rotation_and_sqlite_integration(tmp_path: Path) -> None:
    db = Database(f"sqlite:///{(tmp_path / 'rec.db').as_posix()}")
    discovered = tuple(_item(f"spotify:playlist:disc-{i}", f"Disc {i}") for i in range(8))
    user_lists = (
        _item("spotify:playlist:learned-0", "My Fav 0", SpotifyPlaylistSource.USER),
        _item("spotify:playlist:user-only", "User Archive", SpotifyPlaylistSource.USER),
    )
    env = EnvironmentPayload(temperature_c=21.0, pressure_hpa=1013.0, humidity_pct=50.0)
    now = datetime(2026, 12, 16, 10, 30, tzinfo=UTC)
    recommender = PlaylistRecommender(recommended_limit=6, min_discovered_mix=2)

    try:
        snapshot = db.initialize()

        # 1) Cold start (empty SQLite history) -> 6 discovered + user lists below
        cold = recommender.recommend(
            mood=SpotifyMood.FOCUS,
            environment=env,
            history=(),
            discovered_pool=discovered,
            user_playlists=user_lists,
            now=now,
            rotation_step=0,
        )
        assert cold.mood == SpotifyMood.FOCUS
        assert [i.source for i in cold.items[:6]] == [SpotifyPlaylistSource.DISCOVERED] * 6
        assert [i.uri for i in cold.items[6:]] == [
            "spotify:playlist:learned-0",
            "spotify:playlist:user-only",
        ]

        # 2) Persist 5 matching playlists into SQLite -> mix keeps top 4 LEARNED + 2 DISCOVERED
        with db.session() as session:
            for idx in range(5):
                record_spotify_play(
                    session,
                    spotify_user_id="user-1",
                    profile_id=snapshot.default_profile.id,
                    playlist_uri=f"spotify:playlist:learned-{idx}",
                    playlist_name=f"Learned {idx}",
                    temperature_c=21.0,
                    pressure_hpa=1013.0,
                    humidity_pct=50.0,
                    played_at=now - timedelta(hours=idx + 1),
                )
            history = list_spotify_play_history(session, spotify_user_id="user-1")

        mixed_a = recommender.recommend(
            mood=SpotifyMood.FOCUS,
            environment=env,
            history=history,
            discovered_pool=discovered,
            user_playlists=user_lists,
            profile_id=snapshot.default_profile.id,
            now=now,
            rotation_step=0,
        )
        mixed_b = recommender.recommend(
            mood=SpotifyMood.FOCUS,
            environment=env,
            history=history,
            discovered_pool=discovered,
            user_playlists=user_lists,
            profile_id=snapshot.default_profile.id,
            now=now,
            rotation_step=2,
        )

        # Top 4 learned + 2 discovered + non-duplicate user playlist
        assert [i.source for i in mixed_a.items[:4]] == [SpotifyPlaylistSource.LEARNED] * 4
        assert [i.source for i in mixed_a.items[4:6]] == [SpotifyPlaylistSource.DISCOVERED] * 2
        # learned-0 was already recommended, so user section only contains user-only
        assert [i.uri for i in mixed_a.items[6:]] == ["spotify:playlist:user-only"]
        assert mixed_a.items[6].source == SpotifyPlaylistSource.USER
        # Without sensors history cannot be matched: no learned items, user lists stay
        no_env = recommender.recommend(
            mood=None,
            environment=None,
            history=history,
            discovered_pool=(),
            user_playlists=user_lists,
            now=now,
        )
        assert no_env.mood is None
        assert [i.uri for i in no_env.items] == [i.uri for i in user_lists]

        # Rotation changes the discovered mix items
        assert [i.uri for i in mixed_a.items[4:6]] != [i.uri for i in mixed_b.items[4:6]]
    finally:
        db.close()
