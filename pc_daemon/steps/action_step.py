from collections.abc import Iterable
from typing import Any, Final, TypeAlias

from pydantic import TypeAdapter

from pc_daemon.steps.audio import AudioStep
from pc_daemon.steps.delay import DelaySleepStep
from pc_daemon.steps.keyboard import KeyboardStep

ActionStep: TypeAlias = KeyboardStep | AudioStep | DelaySleepStep

_ACTION_STEP_ADAPTER: Final[TypeAdapter[ActionStep]] = TypeAdapter(ActionStep)


def parse_action_step(raw: object) -> ActionStep:
    """Validate and deserialize a raw dict into a typed ActionStep variant."""
    return _ACTION_STEP_ADAPTER.validate_python(raw)


def parse_action_steps(raw_steps: Iterable[object]) -> tuple[ActionStep, ...]:
    return tuple(parse_action_step(raw) for raw in raw_steps)


def dump_action_steps(steps: Iterable[ActionStep]) -> list[dict[str, Any]]:
    """Serialize steps to the JSON form stored in the database."""
    return [step.model_dump(mode="json") for step in steps]
