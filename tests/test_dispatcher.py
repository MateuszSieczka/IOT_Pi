import threading
from collections.abc import Iterator

import pytest

from pc_daemon.dispatcher import ActionDispatcher
from pc_daemon.plugins.base import ActionPlugin, ExecutionContext, PluginRegistry
from pc_daemon.steps import DelaySleepStep, KeyboardTapStep, PluginName, SleepParams, TapParams
from shared.protocol import FeedbackPayload

CONTEXT = ExecutionContext(active_process="code.exe")


class Keyboard(ActionPlugin[KeyboardTapStep]):
    """Remembers pressed keys; "x" does not work and "f1" has something to say."""

    name = PluginName.KEYBOARD

    def __init__(self) -> None:
        self.pressed: list[str] = []

    def execute(self, step: KeyboardTapStep, ctx: ExecutionContext) -> FeedbackPayload | None:
        if step.params.key == "x":
            raise RuntimeError("boom")
        self.pressed.append(step.params.key)
        return FeedbackPayload(text="Help") if step.params.key == "f1" else None


class Macros:
    def __init__(self) -> None:
        self.keyboard = Keyboard()
        self.feedback: list[FeedbackPayload] = []
        plugins = PluginRegistry()
        plugins.register(self.keyboard)
        self.dispatcher = ActionDispatcher(plugins, on_feedback=self.feedback.append)


@pytest.fixture
def macros() -> Iterator[Macros]:
    running = Macros()
    yield running
    running.dispatcher.close()


def _tap(key: str) -> KeyboardTapStep:
    return KeyboardTapStep(params=TapParams(key=key))


def _sleep(ms: int) -> DelaySleepStep:
    return DelaySleepStep(params=SleepParams(ms=ms))


def test_steps_run_in_order_and_the_label_confirms_them(macros: Macros) -> None:
    steps = (_tap("a"), _sleep(15), _tap("b"))
    macros.dispatcher.dispatch(steps, CONTEXT, default_label="Typed").result(timeout=2.0)
    assert macros.keyboard.pressed == ["a", "b"]
    macros.dispatcher.dispatch((_tap("f1"), _tap("c")), CONTEXT, "Typed").result(timeout=2.0)
    assert macros.feedback == [FeedbackPayload(text="Typed"), FeedbackPayload(text="Help")]


def test_failed_step_ends_the_macro_and_is_reported(macros: Macros) -> None:
    macros.dispatcher.dispatch((_tap("x"), _tap("a")), CONTEXT).result(timeout=2.0)
    assert macros.keyboard.pressed == []
    assert [feedback.ok for feedback in macros.feedback] == [False]


def test_waiting_macros_do_not_hold_up_others(macros: Macros) -> None:
    # More waiting macros than there are worker threads
    waiting = [macros.dispatcher.dispatch((_sleep(400), _tap("z")), CONTEXT) for _ in range(6)]
    macros.dispatcher.dispatch((_tap("a"),), CONTEXT).result(timeout=2.0)
    assert macros.keyboard.pressed == ["a"]
    assert not any(future.done() for future in waiting)


def test_macro_that_ends_at_once_does_not_block_the_next_one() -> None:
    macros = Macros()

    def dispatch_many() -> None:
        for _ in range(200):
            macros.dispatcher.dispatch((_sleep(0),), CONTEXT)

    thread = threading.Thread(target=dispatch_many, daemon=True)
    thread.start()
    thread.join(timeout=5.0)
    # Closing would wait for the same lock, so it comes only after the check
    assert not thread.is_alive()
    macros.dispatcher.close()
