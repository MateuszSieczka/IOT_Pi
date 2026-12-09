import logging
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import TypeAlias

from pc_daemon.plugins.base import ExecutionContext, PluginRegistry
from pc_daemon.steps import ActionStep, DelaySleepStep
from shared.protocol import FeedbackPayload

logger = logging.getLogger(__name__)

FeedbackCallback: TypeAlias = Callable[[FeedbackPayload], None]


class ActionDispatcher:
    """Executes multi-step action sequences without blocking the engine loop."""

    def __init__(
        self,
        registry: PluginRegistry,
        on_feedback: FeedbackCallback | None = None,
        max_workers: int = 4,
    ) -> None:
        self._registry = registry
        self._on_feedback = on_feedback
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="gizmo-act")

    def dispatch(
        self,
        steps: tuple[ActionStep, ...],
        ctx: ExecutionContext,
        default_label: str = "",
    ) -> Future[None]:
        """Submit a macro step sequence for asynchronous execution."""
        return self._executor.submit(self._execute_steps, steps, ctx, default_label)

    def close(self, wait: bool = False) -> None:
        self._executor.shutdown(wait=wait)

    def _execute_steps(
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
                        time.sleep(step.params.ms / 1000.0)
                    continue

                plugin = self._registry.get(step.plugin)
                result = plugin.execute(step, ctx)
                if result is not None:
                    last_feedback = result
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
