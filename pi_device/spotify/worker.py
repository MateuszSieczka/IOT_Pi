import logging
import queue
import threading
from collections.abc import Callable
from typing import Final

from shared.threads import THREAD_STOP_TIMEOUT_S

logger = logging.getLogger(__name__)

TICK_S: Final[float] = 0.1


class Worker:
    """Runs actions one by one on its own thread and a regular step in between.

    An unexpected error is logged instead of ending the thread.
    """

    def __init__(self, name: str, on_tick: Callable[[], None]) -> None:
        self._on_tick = on_tick
        self._queue: queue.Queue[Callable[[], None] | None] = queue.Queue()
        self._thread = threading.Thread(target=self._run, name=name, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._queue.put(None)
        if self._thread.is_alive():
            self._thread.join(timeout=THREAD_STOP_TIMEOUT_S)

    def post(self, action: Callable[[], None]) -> None:
        self._queue.put(action)

    def _run(self) -> None:
        while True:
            try:
                action = self._queue.get(timeout=TICK_S)
            except queue.Empty:
                self._run_step(self._on_tick)
                continue
            if action is None:
                return
            self._run_step(action)
            self._run_step(self._on_tick)

    def _run_step(self, step: Callable[[], None]) -> None:
        try:
            step()
        except Exception:
            logger.exception("Unexpected error in %s", self._thread.name)
