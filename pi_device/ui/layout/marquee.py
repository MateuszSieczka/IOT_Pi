"""Timeline of looping text: rest, slide left until a second copy takes its place, repeat."""

import math
from dataclasses import dataclass
from typing import Final

PAUSE_S: Final[float] = 1.5
SPEED_PX_PER_S: Final[float] = 20.0
# Space between the copies relative to the visible line, as on Android.
GAP_RATIO: Final[float] = 1 / 3

# Keeps a frame drawn exactly on time from falling just short of its pixel.
_ROUNDING_TOLERANCE_PX: Final[float] = 1e-6


@dataclass(frozen=True, slots=True)
class MarqueeState:
    """Where to draw both copies of the text and for how long they stay there."""

    positions: tuple[int, int]
    still_for: float


def marquee_state(text_width: int, line_width: int, elapsed: float) -> MarqueeState:
    """Return the state of text shown for elapsed seconds in a line of the given width.

    The text moves by whole pixels and still_for tells when the next one is due, so the
    movement is even at any frame rate that keeps up with SPEED_PX_PER_S.
    """
    loop_px = text_width + round(line_width * GAP_RATIO)
    phase = elapsed % (PAUSE_S + loop_px / SPEED_PX_PER_S)
    if phase < PAUSE_S:
        return MarqueeState(positions=(0, loop_px), still_for=PAUSE_S - phase)

    distance_px = (phase - PAUSE_S) * SPEED_PX_PER_S
    shift = math.floor(distance_px + _ROUNDING_TOLERANCE_PX)
    still_for = (shift + 1 - distance_px) / SPEED_PX_PER_S
    return MarqueeState(positions=(-shift, loop_px - shift), still_for=still_for)
