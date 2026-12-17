from typing import Final

from pi_device.input_events import ButtonEvent, EncoderEvent
from shared.protocol import ButtonControl, ButtonGesture

# Gray-code quadrature transition table indexed by (prev_ab << 2) | curr_ab.
_QUAD_TABLE: Final[tuple[int, ...]] = (
    0,
    -1,
    1,
    0,
    1,
    0,
    0,
    -1,
    -1,
    0,
    0,
    1,
    0,
    1,
    -1,
    0,
)


class ButtonDebouncer:
    """Filters mechanical contact bounce by requiring a stable level for debounce_s."""

    def __init__(self, debounce_s: float = 0.03, initial_pressed: bool = False) -> None:
        self._debounce_s = debounce_s
        self._stable = initial_pressed
        self._raw = initial_pressed
        self._changed_at = 0.0

    def sample(self, raw_pressed: bool, now: float) -> bool | None:
        """Return the new stable state on a debounced transition, or None if unchanged."""
        if raw_pressed != self._raw:
            self._raw = raw_pressed
            self._changed_at = now
            return None
        if raw_pressed != self._stable and (now - self._changed_at) >= self._debounce_s:
            self._stable = raw_pressed
            return self._stable
        return None


class ButtonStateMachine:
    """Detects short, double, and long press gestures from press/release edges."""

    def __init__(
        self,
        button: ButtonControl,
        long_press_s: float = 0.65,
        double_click_s: float = 0.25,
    ) -> None:
        self._button = button
        self._long_press_s = long_press_s
        self._double_click_s = double_click_s

        self._pressed = False
        self._press_started_at = 0.0
        self._long_fired = False
        self._pending_short_at: float | None = None

    def on_edge(self, pressed: bool, now: float) -> list[ButtonEvent]:
        """Process a press/release transition; emits DOUBLE immediately on second release."""
        if pressed == self._pressed:
            return []
        self._pressed = pressed

        if pressed:
            self._press_started_at = now
            self._long_fired = False
            return []

        if self._long_fired:
            self._long_fired = False
            return []

        if self._pending_short_at is not None and now <= self._pending_short_at:
            self._pending_short_at = None
            return [ButtonEvent(self._button, ButtonGesture.DOUBLE)]

        self._pending_short_at = now + self._double_click_s
        return []

    def tick(self, now: float) -> list[ButtonEvent]:
        """Emit LONG while held past threshold, or SHORT once double-click window expires."""
        events: list[ButtonEvent] = []
        if (
            self._pressed
            and not self._long_fired
            and now - self._press_started_at >= self._long_press_s
        ):
            self._long_fired = True
            self._pending_short_at = None
            events.append(ButtonEvent(self._button, ButtonGesture.LONG))
        elif (
            not self._pressed
            and self._pending_short_at is not None
            and now >= self._pending_short_at
        ):
            self._pending_short_at = None
            events.append(ButtonEvent(self._button, ButtonGesture.SHORT))
        return events


class CardDetector:
    """Reports a card when it is put on the reader, not all the time it lies there."""

    def __init__(self, gone_after_s: float = 1.0) -> None:
        # The reader misses many reads of a card that does not move.
        self._gone_after_s = gone_after_s
        self._uid: str | None = None
        self._seen_at = 0.0

    def is_new(self, uid: str, now: float) -> bool:
        """Tell whether the card that was just read has not been there a moment ago."""
        stays = uid == self._uid and now - self._seen_at < self._gone_after_s
        self._uid = uid
        self._seen_at = now
        return not stays


class QuadratureDecoder:
    """Decodes 2-bit Gray-code quadrature transitions into signed detents."""

    def __init__(self, initial_a: int = 1, initial_b: int = 1, steps_per_detent: int = 4) -> None:
        self._state = ((initial_a & 1) << 1) | (initial_b & 1)
        self._steps_per_detent = max(1, steps_per_detent)
        self._accum = 0

    def update(self, a: int, b: int) -> int:
        curr = ((a & 1) << 1) | (b & 1)
        step = _QUAD_TABLE[(self._state << 2) | curr]
        self._state = curr
        self._accum += step

        if self._accum >= self._steps_per_detent:
            self._accum -= self._steps_per_detent
            return 1
        if self._accum <= -self._steps_per_detent:
            self._accum += self._steps_per_detent
            return -1
        return 0


class EncoderAggregator:
    """Batches rapid encoder detents over a short time window to avoid MQTT flooding."""

    def __init__(self, window_s: float = 0.05) -> None:
        self._window_s = window_s
        self._delta = 0
        self._flush_at: float | None = None

    def add(self, delta: int, now: float) -> None:
        if delta == 0:
            return
        if self._flush_at is None:
            self._flush_at = now + self._window_s
        self._delta += delta

    def poll(self, now: float) -> EncoderEvent | None:
        if self._flush_at is None or now < self._flush_at:
            return None
        delta = self._delta
        self._delta = 0
        self._flush_at = None
        return EncoderEvent(delta=delta) if delta != 0 else None
