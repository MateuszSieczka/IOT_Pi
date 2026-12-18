from datetime import datetime, timedelta
from typing import Final

import pytest

from pi_device.mood import MoodClassifier
from shared.protocol import EnvironmentPayload, Mood, MoodPayload, PressureTrend


def measured(temperature_c: float, pressure_hpa: float, humidity_pct: float) -> EnvironmentPayload:
    return EnvironmentPayload(
        temperature_c=temperature_c, pressure_hpa=pressure_hpa, humidity_pct=humidity_pct
    )


MILD: Final[EnvironmentPayload] = measured(21.0, 1013.0, 50.0)
STORM: Final[EnvironmentPayload] = measured(16.0, 990.0, 82.0)


@pytest.mark.parametrize(
    ("reading", "when", "expected"),
    [
        pytest.param(MILD, datetime(2026, 12, 16, 10, 30), Mood.FOCUS, id="workday"),
        pytest.param(STORM, datetime(2026, 12, 16, 11, 0), Mood.COZY, id="cold, wet workday"),
        pytest.param(
            measured(26.0, 1022.0, 40.0), datetime(2026, 7, 18, 10, 0), Mood.UPBEAT, id="summer"
        ),
        pytest.param(MILD, datetime(2026, 6, 17, 19, 30), Mood.CHILL, id="evening"),
        pytest.param(MILD, datetime(2026, 6, 20, 14, 0), Mood.CHILL, id="weekend"),
        pytest.param(MILD, datetime(2026, 12, 16, 23, 30), Mood.NIGHT, id="night"),
    ],
)
def test_mood_suits_weather_and_time(
    reading: EnvironmentPayload, when: datetime, expected: Mood
) -> None:
    assert MoodClassifier().update(reading, now=when).mood == expected


def test_pressure_trend_is_counted_over_a_limited_time() -> None:
    start = datetime(2026, 12, 16, 12, 0)
    classifier = MoodClassifier()

    def measure(pressure_hpa: float, *, minute: int) -> MoodPayload:
        reading = measured(21.0, pressure_hpa, 50.0)
        return classifier.update(reading, now=start + timedelta(minutes=minute))

    assert measure(1015.0, minute=0).pressure_trend == PressureTrend.STABLE
    assert measure(1014.4, minute=5).pressure_trend == PressureTrend.STABLE
    dropped = measure(1011.0, minute=20)
    assert (dropped.pressure_trend, dropped.pressure_delta_hpa) == (PressureTrend.FALLING, -4.0)
    settled = measure(1011.2, minute=130)
    assert settled.pressure_trend == PressureTrend.STABLE
    risen = measure(1015.0, minute=145)
    assert (risen.pressure_trend, risen.pressure_delta_hpa) == (PressureTrend.RISING, 3.8)


def test_mood_changes_only_when_another_fits_clearly_better() -> None:
    noon = datetime(2026, 7, 15, 14, 0)
    borderline = measured(26.5, 1021.0, 50.0)
    # On its own this weather is upbeat, yet it is not enough to end the focus
    assert MoodClassifier().update(borderline, now=noon).mood == Mood.UPBEAT

    classifier = MoodClassifier()
    assert classifier.update(measured(22.0, 1021.0, 50.0), now=noon).mood == Mood.FOCUS
    assert classifier.update(borderline, now=noon).mood == Mood.FOCUS
    assert classifier.update(measured(27.0, 1026.0, 38.0), now=noon).mood == Mood.UPBEAT


def test_reason_names_what_mattered_most() -> None:
    assessment = MoodClassifier().update(STORM, now=datetime(2026, 12, 16, 11, 0))
    assert assessment.reason == ("cool 16.0°C", "low pressure", "humid 82%")
