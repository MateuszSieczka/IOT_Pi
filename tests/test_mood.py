from datetime import datetime, timedelta

import pytest

from pc_daemon.spotify import (
    MoodClassifier,
    MoodProfile,
    MoodRegistry,
    PressureTrend,
    SignalKey,
    create_default_mood_registry,
    score_moods,
)
from shared.protocol import EnvironmentPayload, SpotifyMood


def test_default_mood_registry_covers_every_mood() -> None:
    registry = create_default_mood_registry()
    profiles = registry.all()
    assert {p.mood for p in profiles} == set(SpotifyMood)
    assert all(p.weights for p in profiles)

    incomplete = MoodRegistry()
    incomplete.register(MoodProfile(mood=SpotifyMood.COZY, weights={SignalKey.COOL: 1.0}))
    with pytest.raises(ValueError, match="Missing mood profiles"):
        incomplete.require_all(SpotifyMood)


@pytest.mark.parametrize(
    ("reading", "trend", "when", "expected"),
    [
        # Workday morning/midday in mild conditions -> FOCUS
        (
            EnvironmentPayload(temperature_c=21.0, pressure_hpa=1013.0, humidity_pct=50.0),
            PressureTrend.STABLE,
            datetime(2026, 12, 16, 10, 30),  # Wednesday
            SpotifyMood.FOCUS,
        ),
        # Cool + falling/low pressure + humid -> COZY
        (
            EnvironmentPayload(temperature_c=17.5, pressure_hpa=996.0, humidity_pct=72.0),
            PressureTrend.FALLING,
            datetime(2026, 12, 16, 11, 0),
            SpotifyMood.COZY,
        ),
        # Warm + high/rising pressure + crisp air -> UPBEAT
        (
            EnvironmentPayload(temperature_c=26.0, pressure_hpa=1022.0, humidity_pct=40.0),
            PressureTrend.RISING,
            datetime(2026, 7, 15, 14, 0),
            SpotifyMood.UPBEAT,
        ),
        # Weekday evening in mild conditions -> CHILL
        (
            EnvironmentPayload(temperature_c=21.5, pressure_hpa=1013.0, humidity_pct=50.0),
            PressureTrend.STABLE,
            datetime(2026, 6, 17, 19, 30),
            SpotifyMood.CHILL,
        ),
        # Weekend afternoon in mild conditions -> CHILL
        (
            EnvironmentPayload(temperature_c=21.0, pressure_hpa=1013.0, humidity_pct=50.0),
            PressureTrend.STABLE,
            datetime(2026, 6, 20, 14, 0),  # Saturday
            SpotifyMood.CHILL,
        ),
        # Late night in calm room -> NIGHT
        (
            EnvironmentPayload(temperature_c=21.0, pressure_hpa=1013.0, humidity_pct=50.0),
            PressureTrend.STABLE,
            datetime(2026, 12, 16, 23, 30),
            SpotifyMood.NIGHT,
        ),
        # Freezing stormy night -> COZY overrides NIGHT
        (
            EnvironmentPayload(temperature_c=16.0, pressure_hpa=990.0, humidity_pct=82.0),
            PressureTrend.FALLING,
            datetime(2026, 12, 16, 23, 30),
            SpotifyMood.COZY,
        ),
    ],
)
def test_score_moods_selects_expected_vibe(
    reading: EnvironmentPayload,
    trend: PressureTrend,
    when: datetime,
    expected: SpotifyMood,
) -> None:
    scores = score_moods(reading, trend, when)
    winner = max(scores, key=lambda m: scores[m])
    assert winner == expected


def test_pressure_trend_window_and_expiration() -> None:
    base = datetime(2026, 12, 16, 12, 0)
    clf = MoodClassifier(pressure_window_s=3600.0, trend_threshold_hpa=1.5)

    first = clf.update(
        EnvironmentPayload(temperature_c=21.0, pressure_hpa=1015.0, humidity_pct=50.0),
        now=base,
    )
    assert first.pressure_trend == PressureTrend.STABLE
    assert first.pressure_delta_hpa == 0.0

    # Small sensor noise stays STABLE
    noisy = clf.update(
        EnvironmentPayload(temperature_c=21.0, pressure_hpa=1014.4, humidity_pct=50.0),
        now=base + timedelta(minutes=5),
    )
    assert noisy.pressure_trend == PressureTrend.STABLE

    # Clear barometric drop -> FALLING
    drop = clf.update(
        EnvironmentPayload(temperature_c=19.5, pressure_hpa=1011.0, humidity_pct=60.0),
        now=base + timedelta(minutes=20),
    )
    assert drop.pressure_trend == PressureTrend.FALLING
    assert drop.pressure_delta_hpa == pytest.approx(-4.0)

    # After the 1-hour window passes with steady pressure, trend settles back to STABLE
    settled = clf.update(
        EnvironmentPayload(temperature_c=19.5, pressure_hpa=1011.2, humidity_pct=60.0),
        now=base + timedelta(minutes=85),
    )
    assert settled.pressure_trend == PressureTrend.STABLE

    # Barometric rise -> RISING
    rising = clf.update(
        EnvironmentPayload(temperature_c=24.0, pressure_hpa=1015.0, humidity_pct=45.0),
        now=base + timedelta(minutes=100),
    )
    assert rising.pressure_trend == PressureTrend.RISING
    assert rising.pressure_delta_hpa == pytest.approx(3.8)


def test_hysteresis_prevents_boundary_flicker_and_allows_clear_switch() -> None:
    when = datetime(2026, 7, 15, 14, 0)
    clf = MoodClassifier(hysteresis_margin=0.8)

    focus_env = EnvironmentPayload(temperature_c=22.0, pressure_hpa=1014.0, humidity_pct=48.0)
    assert clf.update(focus_env, now=when).mood == SpotifyMood.FOCUS

    # Mild warmth nudges UPBEAT slightly ahead of FOCUS, but below hysteresis margin -> stays FOCUS
    borderline = EnvironmentPayload(temperature_c=25.0, pressure_hpa=1017.5, humidity_pct=45.0)
    border_scores = score_moods(borderline, PressureTrend.RISING, when)
    assert 0.0 < (border_scores[SpotifyMood.UPBEAT] - border_scores[SpotifyMood.FOCUS]) < 0.8
    assert clf.update(borderline, now=when + timedelta(minutes=1)).mood == SpotifyMood.FOCUS

    # Clear hot high-pressure jump exceeds hysteresis -> switches cleanly to UPBEAT
    hot = EnvironmentPayload(temperature_c=27.0, pressure_hpa=1024.0, humidity_pct=38.0)
    assert clf.update(hot, now=when + timedelta(minutes=2)).mood == SpotifyMood.UPBEAT


def test_recompute_tracks_time_of_day_and_expires_stale_pressure_trend() -> None:
    now = datetime(2026, 6, 17, 21, 50)
    clf = MoodClassifier(clock=lambda: now, pressure_window_s=3600.0)

    clf.update(EnvironmentPayload(temperature_c=21.0, pressure_hpa=1016.0, humidity_pct=50.0))
    dropped = clf.update(
        EnvironmentPayload(temperature_c=21.0, pressure_hpa=1013.0, humidity_pct=50.0),
        now=now + timedelta(minutes=2),
    )
    assert dropped.mood == SpotifyMood.CHILL
    assert dropped.pressure_trend == PressureTrend.FALLING

    # 20 minutes later -> late night switches to NIGHT (pressure trend still in 1h window)
    now = datetime(2026, 6, 17, 22, 10)
    updated = clf.recompute()
    assert updated is not None
    assert updated.mood == SpotifyMood.NIGHT
    assert "late night" in updated.reason

    # 2 hours later without new readings -> stale pressure trend expires back to STABLE
    now = datetime(2026, 6, 18, 0, 15)
    expired = clf.recompute()
    assert expired is not None
    assert expired.pressure_trend == PressureTrend.STABLE
    assert expired.pressure_delta_hpa == 0.0


def test_custom_mood_registry_drives_scoring_and_automatic_reasons() -> None:
    registry = MoodRegistry()
    registry.register(
        MoodProfile(
            mood=SpotifyMood.COZY,
            weights={SignalKey.HUMID: 5.0, SignalKey.COOL: 2.0},
        )
    )
    registry.register(
        MoodProfile(
            mood=SpotifyMood.UPBEAT,
            weights={SignalKey.DRY_CRISP: 5.0},
        )
    )

    clf = MoodClassifier(registry=registry, clock=lambda: datetime(2026, 7, 15, 14, 0))
    res = clf.update(EnvironmentPayload(temperature_c=17.0, pressure_hpa=1013.0, humidity_pct=80.0))
    assert res.mood == SpotifyMood.COZY
    assert "humid 80%" in res.reason
    assert "cool 17.0°C" in res.reason
