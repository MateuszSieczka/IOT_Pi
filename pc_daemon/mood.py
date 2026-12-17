from collections import deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Final

from pc_daemon.time_utils import to_local_time
from shared.protocol import EnvironmentPayload, SpotifyMood

DEFAULT_PRESSURE_WINDOW_S: Final[float] = 7200.0  # 2-hour barometric trend window
MAX_PRESSURE_SAMPLES: Final[int] = 512
PRESSURE_TREND_THRESHOLD_HPA: Final[float] = 1.5
HYSTERESIS_MARGIN: Final[float] = 0.65
REASON_CONTRIBUTION_MIN: Final[float] = 0.25


class PressureTrend(StrEnum):
    FALLING = "falling"
    STABLE = "stable"
    RISING = "rising"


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
class MoodAssessment:
    """Result of classifying ambient sensor readings + local calendar/clock into a vibe."""

    mood: SpotifyMood
    pressure_trend: PressureTrend
    pressure_delta_hpa: float
    reason: str


@dataclass(frozen=True, slots=True)
class MoodProfile:
    """Declarative scoring specification for one vibe."""

    mood: SpotifyMood
    weights: Mapping[SignalKey, float]
    base_score: float = 0.0

    def evaluate(self, signals: Mapping[SignalKey, Signal]) -> tuple[float, str]:
        """Return (total_score, explanation) derived directly from positive signal contributions."""
        contributions = [
            (weight * signals[key].strength, signals[key].label)
            for key, weight in self.weights.items()
        ]
        total = self.base_score + sum(score for score, _ in contributions)
        top_labels = [
            label
            for score, label in sorted(contributions, key=lambda item: item[0], reverse=True)
            if score > REASON_CONTRIBUTION_MIN
        ]
        reason = " · ".join(list(dict.fromkeys(top_labels))[:3]) or self.mood.value
        return total, reason


class MoodRegistry:
    """Registry of declarative MoodProfile definitions (open for extension)."""

    def __init__(self) -> None:
        self._profiles: dict[SpotifyMood, MoodProfile] = {}

    def register(self, profile: MoodProfile) -> None:
        self._profiles[profile.mood] = profile

    def get(self, mood: SpotifyMood) -> MoodProfile:
        return self._profiles[mood]

    def all(self) -> tuple[MoodProfile, ...]:
        return tuple(self._profiles.values())

    def require_all(self, moods: Iterable[SpotifyMood]) -> None:
        missing = [mood.value for mood in moods if mood not in self._profiles]
        if missing:
            raise ValueError(f"Missing mood profiles: {', '.join(missing)}")

    def evaluate_all(
        self, signals: Mapping[SignalKey, Signal]
    ) -> dict[SpotifyMood, tuple[float, str]]:
        if not self._profiles:
            raise ValueError("MoodRegistry contains no registered mood profiles")
        return {mood: profile.evaluate(signals) for mood, profile in self._profiles.items()}


def _ramp(value: float, start: float, end: float) -> float:
    """Linearly map value from 0.0 at start to 1.0 at end (clamped to [0, 1])."""
    if start == end:
        return 1.0 if value >= end else 0.0
    return max(0.0, min(1.0, (value - start) / (end - start)))


def _band(value: float, low: float, high: float, margin: float = 2.0) -> float:
    """Return 1.0 inside [low, high], tapering linearly to 0.0 over margin outside."""
    if low <= value <= high:
        return 1.0
    dist = (low - value) if value < low else (value - high)
    return max(0.0, 1.0 - dist / margin)


def _flag(condition: bool, label: str) -> Signal:
    return Signal(1.0 if condition else 0.0, label)


def extract_signals(
    reading: EnvironmentPayload,
    trend: PressureTrend,
    now: datetime,
) -> dict[SignalKey, Signal]:
    """Compute all normalized sensor and calendar/clock signals once per evaluation."""
    local = to_local_time(now)
    t = reading.temperature_c
    p = reading.pressure_hpa
    h = reading.humidity_pct

    hour = local.hour
    is_weekend = local.weekday() >= 5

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
        SignalKey.COLD_SEASON: _flag(local.month in (11, 12, 1, 2, 3), "cool season"),
        SignalKey.WARM_SEASON: _flag(local.month in (5, 6, 7, 8, 9), "warm season"),
    }


def create_default_mood_registry() -> MoodRegistry:
    registry = MoodRegistry()
    registry.register(
        MoodProfile(
            mood=SpotifyMood.COZY,
            weights={
                SignalKey.COOL: 2.5,
                SignalKey.LOW_PRESSURE: 2.0,
                SignalKey.HUMID: 1.3,
                SignalKey.PRESSURE_FALLING: 1.0,
                SignalKey.EVENING: 0.6,
                SignalKey.COLD_SEASON: 0.4,
                SignalKey.WARM: -1.8,
            },
        )
    )
    registry.register(
        MoodProfile(
            mood=SpotifyMood.FOCUS,
            weights={
                SignalKey.WORKDAY: 2.3,
                SignalKey.MILD_TEMP: 1.0,
                SignalKey.COMFY_HUMIDITY: 0.5,
                SignalKey.PRESSURE_STABLE: 0.5,
                SignalKey.WEEKEND: -1.5,
                SignalKey.LATE_NIGHT: -2.2,
                SignalKey.EVENING: -0.9,
            },
        )
    )
    registry.register(
        MoodProfile(
            mood=SpotifyMood.UPBEAT,
            weights={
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
            },
        )
    )
    registry.register(
        MoodProfile(
            mood=SpotifyMood.CHILL,
            weights={
                SignalKey.MILD_TEMP: 0.9,
                SignalKey.NEUTRAL_PRESSURE: 0.7,
                SignalKey.COMFY_HUMIDITY: 0.4,
                SignalKey.EVENING: 1.4,
                SignalKey.WEEKEND: 1.1,
                SignalKey.LATE_NIGHT: -2.0,
            },
        )
    )
    registry.register(
        MoodProfile(
            mood=SpotifyMood.NIGHT,
            base_score=-4.0,
            weights={
                SignalKey.LATE_NIGHT: 7.4,
                SignalKey.COOL: 0.6,
                SignalKey.PRESSURE_STABLE: 0.3,
            },
        )
    )
    registry.require_all(SpotifyMood)
    return registry


def score_moods(
    reading: EnvironmentPayload,
    trend: PressureTrend,
    now: datetime,
    *,
    registry: MoodRegistry | None = None,
) -> dict[SpotifyMood, float]:
    """Compute continuous affinity scores for every registered vibe."""
    active_registry = registry or create_default_mood_registry()
    signals = extract_signals(reading, trend, now)
    return {mood: score for mood, (score, _reason) in active_registry.evaluate_all(signals).items()}


class _PressureWindow:
    """Rolling barometric pressure buffer computing falling/stable/rising trend."""

    def __init__(
        self,
        window_s: float = DEFAULT_PRESSURE_WINDOW_S,
        threshold_hpa: float = PRESSURE_TREND_THRESHOLD_HPA,
    ) -> None:
        self._window_s = max(60.0, window_s)
        self._threshold_hpa = threshold_hpa
        self._samples: deque[tuple[float, float]] = deque(maxlen=MAX_PRESSURE_SAMPLES)

    def record(self, timestamp_s: float, pressure_hpa: float) -> tuple[PressureTrend, float]:
        self._samples.append((timestamp_s, pressure_hpa))
        return self.current(timestamp_s)

    def current(self, now_s: float) -> tuple[PressureTrend, float]:
        cutoff = now_s - self._window_s
        while self._samples and self._samples[0][0] < cutoff:
            self._samples.popleft()
        if len(self._samples) < 2:
            return PressureTrend.STABLE, 0.0
        delta = round(self._samples[-1][1] - self._samples[0][1], 2)
        if delta <= -self._threshold_hpa:
            return PressureTrend.FALLING, delta
        if delta >= self._threshold_hpa:
            return PressureTrend.RISING, delta
        return PressureTrend.STABLE, delta


class MoodClassifier:
    """Stateful ambient-to-vibe classifier backed by a MoodRegistry and hysteresis."""

    def __init__(
        self,
        *,
        registry: MoodRegistry | None = None,
        clock: Callable[[], datetime] | None = None,
        pressure_window_s: float = DEFAULT_PRESSURE_WINDOW_S,
        trend_threshold_hpa: float = PRESSURE_TREND_THRESHOLD_HPA,
        hysteresis_margin: float = HYSTERESIS_MARGIN,
    ) -> None:
        self._registry = registry or create_default_mood_registry()
        self._clock = clock or (lambda: datetime.now().astimezone())
        self._pressure = _PressureWindow(
            window_s=pressure_window_s,
            threshold_hpa=trend_threshold_hpa,
        )
        self._hysteresis_margin = hysteresis_margin
        self._last_reading: EnvironmentPayload | None = None
        self._current: MoodAssessment | None = None

    @property
    def registry(self) -> MoodRegistry:
        return self._registry

    @property
    def current(self) -> MoodAssessment | None:
        return self._current

    def update(
        self,
        reading: EnvironmentPayload,
        *,
        now: datetime | None = None,
    ) -> MoodAssessment:
        """Ingest a fresh environment reading and return the stabilized vibe assessment."""
        ts = to_local_time(now if now is not None else self._clock())
        self._last_reading = reading
        trend, delta = self._pressure.record(ts.timestamp(), reading.pressure_hpa)
        return self._evaluate(reading, trend, delta, ts)

    def recompute(self, *, now: datetime | None = None) -> MoodAssessment | None:
        """Re-evaluate the vibe using the latest sensor reading and current clock."""
        if self._last_reading is None:
            return None
        ts = to_local_time(now if now is not None else self._clock())
        trend, delta = self._pressure.current(ts.timestamp())
        return self._evaluate(self._last_reading, trend, delta, ts)

    def _evaluate(
        self,
        reading: EnvironmentPayload,
        trend: PressureTrend,
        delta_hpa: float,
        now: datetime,
    ) -> MoodAssessment:
        signals = extract_signals(reading, trend, now)
        evaluated = self._registry.evaluate_all(signals)
        best_mood = max(evaluated, key=lambda mood: evaluated[mood][0])

        if (
            self._current is not None
            and best_mood != self._current.mood
            and self._current.mood in evaluated
        ):
            current_score = evaluated[self._current.mood][0]
            if (evaluated[best_mood][0] - current_score) < self._hysteresis_margin:
                best_mood = self._current.mood

        _score, reason = evaluated[best_mood]
        assessment = MoodAssessment(
            mood=best_mood,
            pressure_trend=trend,
            pressure_delta_hpa=delta_hpa,
            reason=reason,
        )
        self._current = assessment
        return assessment
