import logging
import threading
from collections.abc import Callable
from typing import Final

logger = logging.getLogger(__name__)

# How long to wait for a thread to get ready or to finish. The threads are daemons, so one that
# is stuck for longer does not keep the program running.
THREAD_START_TIMEOUT_S: Final[float] = 2.0
THREAD_STOP_TIMEOUT_S: Final[float] = 3.0

_SIGNAL_CHECK_INTERVAL_S: Final[float] = 0.5


def block_until(event: threading.Event) -> None:
    """Keep the main thread waiting for the event, yet able to handle Ctrl+C.

    On Windows a single endless wait would not let the signal handlers run.
    """
    while not event.wait(timeout=_SIGNAL_CHECK_INTERVAL_S):
        pass


def run_step(step: Callable[[], object]) -> None:
    """Run one step of a thread that works in an endless loop.

    An unexpected error is logged instead of ending the thread, because nobody would notice that
    it is gone: the program would keep running, but stop reacting.
    """
    try:
        step()
    except Exception:
        logger.exception("Unexpected error in thread %s", threading.current_thread().name)
