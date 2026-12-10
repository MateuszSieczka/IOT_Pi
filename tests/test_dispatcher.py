import time

from pc_daemon.dispatcher import ActionDispatcher
from pc_daemon.plugins.base import ActionPlugin, ExecutionContext, PluginRegistry
from pc_daemon.steps import (
    ComboParams,
    DelaySleepStep,
    KeyboardAction,
    KeyboardComboStep,
    KeyboardStep,
    KeyboardTapStep,
    PluginName,
    SleepParams,
    TapParams,
)
from shared.protocol import FeedbackPayload


class RecordingPlugin(ActionPlugin[KeyboardStep]):
    name = PluginName.KEYBOARD

    def __init__(self, reply: FeedbackPayload | None = None, fail: bool = False) -> None:
        self.calls: list[tuple[KeyboardStep, ExecutionContext]] = []
        self._reply = reply
        self._fail = fail

    def execute(self, step: KeyboardStep, ctx: ExecutionContext) -> FeedbackPayload | None:
        self.calls.append((step, ctx))
        if self._fail:
            raise RuntimeError("boom")
        return self._reply


def test_dispatcher_executes_multistep_macro_with_delay() -> None:
    registry = PluginRegistry()
    plugin = RecordingPlugin(reply=FeedbackPayload(text="Done"))
    registry.register(plugin)
    feedbacks: list[FeedbackPayload] = []

    dispatcher = ActionDispatcher(registry=registry, on_feedback=feedbacks.append)
    try:
        steps = (
            KeyboardTapStep(params=TapParams(key="a")),
            DelaySleepStep(params=SleepParams(ms=15)),
            KeyboardComboStep(params=ComboParams(keys=("ctrl", "c"))),
        )
        ctx = ExecutionContext(active_process="code.exe")
        dispatcher.dispatch(steps, ctx, default_label="Fallback").result(timeout=2.0)

        assert [c[0].action for c in plugin.calls] == [KeyboardAction.TAP, KeyboardAction.COMBO]
        assert feedbacks == [FeedbackPayload(text="Done", ok=True)]
    finally:
        dispatcher.close()


def test_dispatcher_reports_error_feedback() -> None:
    registry = PluginRegistry()
    registry.register(RecordingPlugin(fail=True))
    feedbacks: list[FeedbackPayload] = []

    dispatcher = ActionDispatcher(registry=registry, on_feedback=feedbacks.append)
    try:
        steps = (KeyboardTapStep(params=TapParams(key="a")),)
        dispatcher.dispatch(steps, ExecutionContext(active_process="*")).result(timeout=2.0)
        assert len(feedbacks) == 1
        assert feedbacks[0].ok is False
    finally:
        dispatcher.close()


def test_dispatcher_delays_do_not_starve_fast_actions() -> None:
    registry = PluginRegistry()
    plugin = RecordingPlugin()
    registry.register(plugin)

    dispatcher = ActionDispatcher(registry=registry, max_workers=2, max_in_flight=16)
    try:
        ctx = ExecutionContext(active_process="code.exe")
        slow = (
            DelaySleepStep(params=SleepParams(ms=400)),
            KeyboardTapStep(params=TapParams(key="z")),
        )
        fast = (KeyboardTapStep(params=TapParams(key="a")),)

        # Launch more sleeping macros than worker threads.
        for _ in range(6):
            dispatcher.dispatch(slow, ctx)

        started = time.monotonic()
        dispatcher.dispatch(fast, ctx).result(timeout=1.0)
        elapsed = time.monotonic() - started

        assert elapsed < 0.25
        assert any(
            isinstance(step, KeyboardTapStep) and step.params.key == "a" for step, _ in plugin.calls
        )
    finally:
        dispatcher.close()
