from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

from pc_daemon.steps import ActionStep, PluginName
from shared.protocol import FeedbackPayload

StepT_contra = TypeVar("StepT_contra", bound=ActionStep, contravariant=True)


@dataclass(frozen=True, slots=True)
class ExecutionContext:
    active_process: str
    delta: int | None = None


class ActionPlugin(ABC, Generic[StepT_contra]):
    """Base interface for pluggable PC action executors (keyboard, audio, Spotify, etc.)."""

    name: PluginName

    @abstractmethod
    def execute(self, step: StepT_contra, ctx: ExecutionContext) -> FeedbackPayload | None: ...

    def close(self) -> None:
        pass


class PluginRegistry:
    """Registry mapping plugin names to active ActionPlugin instances."""

    def __init__(self) -> None:
        self._plugins: dict[PluginName, ActionPlugin[Any]] = {}

    def register(self, plugin: ActionPlugin[Any]) -> None:
        self._plugins[plugin.name] = plugin

    def get(self, name: PluginName) -> ActionPlugin[Any]:
        try:
            return self._plugins[name]
        except KeyError as exc:
            raise KeyError(f"Unknown plugin: {name!r}") from exc

    def close_all(self) -> None:
        for plugin in self._plugins.values():
            plugin.close()
