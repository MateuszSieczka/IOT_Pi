from typing import Any

from pc_daemon.dispatcher import ActionDispatcher
from pc_daemon.models import ActionStep, DelayAction, KeyboardAction, PluginName
from pc_daemon.plugins.base import ActionPlugin, ExecutionContext, PluginRegistry
from shared.protocol import FeedbackPayload


class RecordingPlugin(ActionPlugin):
    name = PluginName.KEYBOARD.value

    def __init__(self, reply: str | None = None, fail: bool = False) -> None:
        self.calls: list[tuple[str, dict[str, Any], ExecutionContext]] = []
        self._reply = reply
        self._fail = fail

    def execute(self, action: str, params: dict[str, Any], ctx: ExecutionContext) -> str | None:
        self.calls.append((action, params, ctx))
        if self._fail:
            raise RuntimeError("boom")
        return self._reply

    def close(self) -> None:
        pass


def test_dispatcher_executes_multistep_macro_with_delay() -> None:
    registry = PluginRegistry()
    plugin = RecordingPlugin(reply="Done")
    registry.register(plugin)
    feedbacks: list[FeedbackPayload] = []

    dispatcher = ActionDispatcher(registry=registry, on_feedback=feedbacks.append)
    try:
        steps = (
            ActionStep(plugin=PluginName.KEYBOARD, action=KeyboardAction.TAP, params={"key": "a"}),
            ActionStep(plugin=PluginName.DELAY, action=DelayAction.SLEEP, params={"ms": 15}),
            ActionStep(
                plugin=PluginName.KEYBOARD,
                action=KeyboardAction.COMBO,
                params={"keys": ["ctrl", "c"]},
            ),
        )
        ctx = ExecutionContext(active_process="code.exe")
        dispatcher.dispatch(steps, ctx, default_label="Fallback").result(timeout=2.0)

        assert [c[0] for c in plugin.calls] == [
            KeyboardAction.TAP.value,
            KeyboardAction.COMBO.value,
        ]
        assert feedbacks == [FeedbackPayload(text="Done", ok=True)]
    finally:
        dispatcher.close()


def test_dispatcher_reports_error_feedback() -> None:
    registry = PluginRegistry()
    registry.register(RecordingPlugin(fail=True))
    feedbacks: list[FeedbackPayload] = []

    dispatcher = ActionDispatcher(registry=registry, on_feedback=feedbacks.append)
    try:
        steps = (ActionStep(plugin=PluginName.KEYBOARD, action=KeyboardAction.TAP, params={}),)
        dispatcher.dispatch(steps, ExecutionContext(active_process="*")).result(timeout=2.0)
        assert len(feedbacks) == 1
        assert feedbacks[0].ok is False
    finally:
        dispatcher.close()
