from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final

from pi_device.time_utils import to_local_time
from shared.completeness import require_all
from shared.protocol import EnvironmentPayload, Mood, MoodPayload, PressureTrend

PRESSURE_WINDOW_S: Final[float] = 2 * 3600.0
PRESSURE_TREND_THRESHOLD_HPA: Final[float] = 1.5
# How much better another mood has to fit to replace the current one.
HYSTERESIS_MARGIN: Final[float] = 0.65
# Signals that speak for a mood less than this are not worth mentioning in its reason.
REASON_MIN_CONTRIBUTION: Final[float] = 0.25
REASON_MAX_SIGNALS: Final[int] = 3


class SignalKey(StrEnum):
    """Orthogonal ambient sensor and calendar/clock features."""

    COOL = "cool"
    WARM = "warm"
    MILD_TEMP = "mild_temp"
    LOW_PRESSURE = "low_pressure"
    HIGH_PRESSURE = "high_pressure"
    NEUTRAL_PRESSURE = "neutral_pressure"
    PRESSURE_FALLING = "pressure_falling"
    PRESSURE_STABLE = "pressure_stable"
    PRESSURE_RISING = "pressure_rising"
    HUMID = "humid"
    DRY_CRISP = "dry_crisp"
    COMFY_HUMIDITY = "comfy_humidity"
    WORKDAY = "workday"
    MORNING = "morning"
    EVENING = "evening"
    WEEKEND = "weekend"
    LATE_NIGHT = "late_night"
    COLD_SEASON = "cold_season"
    WARM_SEASON = "warm_season"


@dataclass(frozen=True, slots=True)
class Signal:
    """Normalized feature activation in [0, 1] paired with its human-readable label."""

    strength: float
    label: str


@dataclass(frozen=True, slots=True)
class MoodProfile:
    """How much each signal speaks for a mood or, when negative, against it."""

    weights: Mapping[SignalKey, float]
    base_score: float = 0.0

    def score(self, signals: Mapping[SignalKey, Signal]) -> float:
        return self.base_score + sum(
            weight * signals[key].strength for key, weight in self.weights.items()
        )

    def explain(self, signals: Mapping[SignalKey, Signal]) -> tuple[str, ...]:
        """Name the signals that speak for the mood the most."""
        contributions = {
            signals[key].label: weight * signals[key].strength
            for key, weight in self.weights.items()
        }
        strongest = sorted(contributions, key=lambda label: contributions[label], reverse=True)
        worth_mentioning = [
            label for label in strongest if contributions[label] > REASON_MIN_CONTRIBUTION
        ]
        return tuple(worth_mentioning[:REASON_MAX_SIGNALS])


def _ramp(value: float, start: float, end: float) -> float:
    """Linearly map value from 0.0 at start to 1.0 at end (clamped to [0, 1])."""
    return max(0.0, min(1.0, (value - start) / (end - start)))


def _band(value: float, low: float, high: float, margin: float) -> float:
    """Return 1.0 inside [low, high], tapering linearly to 0.0 over margin outside."""
    if low <= value <= high:
        return 1.0
    distance = (low - value) if value < low else (value - high)
    return max(0.0, 1.0 - distance / margin)


def _flag(condition: bool, label: str) -> Signal:
    return Signal(1.0 if condition else 0.0, label)


def _read_signals(
    reading: EnvironmentPayload, trend: PressureTrend, local_time: datetime
) -> Mapping[SignalKey, Signal]:
    """Compute all sensor and calendar signals."""
    t = reading.temperature_c
    p = reading.pressure_hpa
    h = reading.humidity_pct

    hour = local_time.hour
    is_weekend = local_time.weekday() >= 5

    return {
        SignalKey.COOL: Signal(_ramp(t, 20.5, 16.0), f"cool {t:.1f}°C"),
        SignalKey.WARM: Signal(_ramp(t, 22.5, 26.5), f"warm {t:.1f}°C"),
        SignalKey.MILD_TEMP: Signal(_band(t, 19.5, 23.5, margin=3.0), f"mild {t:.1f}°C"),
        SignalKey.LOW_PRESSURE: Signal(_ramp(p, 1008.0, 994.0), "low pressure"),
        SignalKey.HIGH_PRESSURE: Signal(_ramp(p, 1016.0, 1026.0), "high pressure"),
        SignalKey.NEUTRAL_PRESSURE: Signal(_band(p, 1007.0, 1020.0, margin=6.0), "steady pressure"),
        SignalKey.PRESSURE_FALLING: _flag(trend == PressureTrend.FALLING, "falling pressure"),
        SignalKey.PRESSURE_STABLE: _flag(trend == PressureTrend.STABLE, "stable pressure"),
        SignalKey.PRESSURE_RISING: _flag(trend == PressureTrend.RISING, "rising pressure"),
        SignalKey.HUMID: Signal(_ramp(h, 58.0, 78.0), f"humid {h:.0f}%"),
        SignalKey.DRY_CRISP: Signal(_ramp(h, 55.0, 35.0), "crisp air"),
        SignalKey.COMFY_HUMIDITY: Signal(_band(h, 35.0, 62.0, margin=12.0), "comfortable air"),
        SignalKey.WORKDAY: _flag((not is_weekend) and (8 <= hour < 17), "workday"),
        SignalKey.MORNING: _flag(6 <= hour < 11, "morning"),
        SignalKey.EVENING: _flag(17 <= hour < 22, "evening"),
        SignalKey.WEEKEND: _flag(is_weekend, "weekend"),
        SignalKey.LATE_NIGHT: _flag(hour >= 22 or hour < 6, "late night"),
        SignalKey.COLD_SEASON: _flag(local_time.month in (11, 12, 1, 2, 3), "cool season"),
        SignalKey.WARM_SEASON: _flag(local_time.month in (5, 6, 7, 8, 9), "warm season"),
    }


_PROFILES: Final[Mapping[Mood, MoodProfile]] = {
    Mood.COZY: MoodProfile(
        {
            SignalKey.COOL: 2.5,
            SignalKey.LOW_PRESSURE: 2.0,
            SignalKey.HUMID: 1.3,
            SignalKey.PRESSURE_FALLING: 1.0,
            SignalKey.EVENING: 0.6,
            SignalKey.COLD_SEASON: 0.4,
            SignalKey.WARM: -1.8,
        }
    ),
    Mood.FOCUS: MoodProfile(
        {
            SignalKey.WORKDAY: 2.3,
            SignalKey.MILD_TEMP: 1.0,
            SignalKey.COMFY_HUMIDITY: 0.5,
            SignalKey.PRESSURE_STABLE: 0.5,
            SignalKey.WEEKEND: -1.5,
            SignalKey.LATE_NIGHT: -2.2,
            SignalKey.EVENING: -0.9,
        }
    ),
    Mood.UPBEAT: MoodProfile(
        {
            SignalKey.WARM: 2.3,
            SignalKey.HIGH_PRESSURE: 1.8,
            SignalKey.DRY_CRISP: 0.6,
            SignalKey.PRESSURE_RISING: 1.0,
            SignalKey.MORNING: 1.0,
            SignalKey.WEEKEND: 0.8,
            SignalKey.WARM_SEASON: 0.4,
            SignalKey.COOL: -1.6,
            SignalKey.LOW_PRESSURE: -1.4,
            SignalKey.LATE_NIGHT: -3.2,
        }
    ),
    Mood.CHILL: MoodProfile(
        {
            SignalKey.MILD_TEMP: 0.9,
            SignalKey.NEUTRAL_PRESSURE: 0.7,
            SignalKey.COMFY_HUMIDITY: 0.4,
            SignalKey.EVENING: 1.4,
            SignalKey.WEEKEND: 1.1,
            SignalKey.LATE_NIGHT: -2.0,
        }
    ),
    Mood.NIGHT: MoodProfile(
        base_score=-4.0,
        weights={
            SignalKey.LATE_NIGHT: 7.4,
            SignalKey.COOL: 0.6,
            SignalKey.PRESSURE_STABLE: 0.3,
        },
    ),
}
require_all(_PROFILES, Mood, "mood profiles")


class _PressureWindow:
    """Recent pressure readings, from which the trend is told."""

    def __init__(self) -> None:
        self._samples: deque[tuple[float, float]] = deque()

    def record(self, timestamp_s: float, pressure_hpa: float) -> tuple[PressureTrend, float]:
        """Add a reading; return the trend and the change since the oldest reading kept."""
        self._samples.append((timestamp_s, pressure_hpa))
        while self._samples[0][0] < timestamp_s - PRESSURE_WINDOW_S:
            self._samples.popleft()
        delta = round(pressure_hpa - self._samples[0][1], 2)
        if delta <= -PRESSURE_TREND_THRESHOLD_HPA:
            return PressureTrend.FALLING, delta
        if delta >= PRESSURE_TREND_THRESHOLD_HPA:
            return PressureTrend.RISING, delta
        return PressureTrend.STABLE, delta


class MoodClassifier:
    """Names the mood of the surroundings and keeps it until another one fits clearly better."""

    def __init__(self) -> None:
        self._pressure = _PressureWindow()
        self._current: Mood | None = None

    def update(self, reading: EnvironmentPayload, *, now: datetime | None = None) -> MoodPayload:
        local_time = to_local_time(now if now is not None else datetime.now().astimezone())
        trend, delta_hpa = self._pressure.record(local_time.timestamp(), reading.pressure_hpa)
        signals = _read_signals(reading, trend, local_time)
        mood = self._choose({mood: p.score(signals) for mood, p in _PROFILES.items()})
        self._current = mood
        return MoodPayload(
            mood=mood,
            pressure_trend=trend,
            pressure_delta_hpa=delta_hpa,
            reason=_PROFILES[mood].explain(signals) or (mood.value,),
        )

    def _choose(self, scores: Mapping[Mood, float]) -> Mood:
        best = max(scores, key=lambda mood: scores[mood])
        if self._current is None or scores[best] - scores[self._current] >= HYSTERESIS_MARGIN:
            return best
        return self._current
