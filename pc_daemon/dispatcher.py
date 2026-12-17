import asyncio
import concurrent.futures
import logging
import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Final, TypeAlias

from pc_daemon.plugins.base import ExecutionContext, PluginRegistry
from pc_daemon.steps import ActionStep, DelaySleepStep
from shared.protocol import FeedbackPayload
from shared.threads import THREAD_START_TIMEOUT_S, THREAD_STOP_TIMEOUT_S

logger = logging.getLogger(__name__)

ACTIONS_FINISH_TIMEOUT_S: Final[float] = 5.0

FeedbackCallback: TypeAlias = Callable[[FeedbackPayload], None]


class ActionDispatcher:
    """Executes multi-step macros on an asyncio loop so delays never occupy worker threads."""

    def __init__(
        self,
        registry: PluginRegistry,
        on_feedback: FeedbackCallback | None = None,
        max_workers: int = 2,
        max_in_flight: int = 32,
    ) -> None:
        self._registry = registry
        self._on_feedback = on_feedback
        self._max_in_flight = max_in_flight

        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="gizmo-act")
        self._loop = asyncio.new_event_loop()
        self._ready = threading.Event()
        self._lock = threading.Lock()
        self._active: set[Future[None]] = set()
        self._closed = False

        self._thread = threading.Thread(target=self._run_loop, name="gizmo-dispatch", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=THREAD_START_TIMEOUT_S)

    def dispatch(
        self,
        steps: tuple[ActionStep, ...],
        ctx: ExecutionContext,
        default_label: str = "",
    ) -> Future[None]:
        """Submit a macro step sequence for asynchronous execution."""
        with self._lock:
            if self._closed or len(self._active) >= self._max_in_flight:
                if not self._closed:
                    logger.warning(
                        "Dropping action: max_in_flight (%d) reached", self._max_in_flight
                    )
                done: Future[None] = Future()
                done.set_result(None)
                return done

            fut = asyncio.run_coroutine_threadsafe(
                self._execute_steps(steps, ctx, default_label),
                self._loop,
            )
            self._active.add(fut)
            fut.add_done_callback(self._release_future)
            return fut

    def wait_idle(self, timeout: float = ACTIONS_FINISH_TIMEOUT_S) -> None:
        """Block until all currently in-flight actions finish."""
        with self._lock:
            pending = tuple(self._active)
        if pending:
            concurrent.futures.wait(pending, timeout=timeout)

    def close(self, wait: bool = False) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            pending = tuple(self._active)

        if wait and pending:
            concurrent.futures.wait(pending, timeout=ACTIONS_FINISH_TIMEOUT_S)

        if self._loop.is_running():
            asyncio.run_coroutine_threadsafe(self._shutdown_loop(), self._loop)
        self._thread.join(timeout=THREAD_STOP_TIMEOUT_S)
        self._pool.shutdown(wait=wait)

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.call_soon(self._ready.set)
        self._loop.run_forever()
        self._loop.close()

    async def _shutdown_loop(self) -> None:
        current = asyncio.current_task()
        tasks = [task for task in asyncio.all_tasks(self._loop) if task is not current]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._loop.stop()

    def _release_future(self, fut: Future[None]) -> None:
        with self._lock:
            self._active.discard(fut)

    async def _execute_steps(
        self,
        steps: tuple[ActionStep, ...],
        ctx: ExecutionContext,
        default_label: str,
    ) -> None:
        last_feedback: FeedbackPayload | None = None
        try:
            for step in steps:
                if isinstance(step, DelaySleepStep):
                    if step.params.ms > 0:
                        await asyncio.sleep(step.params.ms / 1000.0)
                    continue

                plugin = self._registry.get(step.plugin)
                result = await self._loop.run_in_executor(self._pool, plugin.execute, step, ctx)
                if result is not None:
                    last_feedback = result
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Action execution failed")
            if self._on_feedback is not None:
                self._on_feedback(FeedbackPayload(text="Action error", ok=False))
            return

        if self._on_feedback is None:
            return
        if last_feedback is not None:
            self._on_feedback(last_feedback)
        elif default_label:
            self._on_feedback(FeedbackPayload(text=default_label, ok=True))
