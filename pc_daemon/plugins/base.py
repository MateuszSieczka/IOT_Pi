from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class ExecutionContext:
    active_process: str
    delta: int = 0


class ActionPlugin(ABC):
    name: str

    @abstractmethod
    def execute(self, action: str, params: dict[str, Any], ctx: ExecutionContext) -> str | None: ...

    def close(self) -> None:
        pass


class PluginRegistry:
    def __init__(self) -> None:
        self._plugins: dict[str, ActionPlugin] = {}

    def register(self, plugin: ActionPlugin) -> None:
        self._plugins[plugin.name] = plugin

    def get(self, name: str) -> ActionPlugin:
        try:
            return self._plugins[name]
        except KeyError as exc:
            raise KeyError(f"Unknown plugin: {name!r}") from exc

    def close_all(self) -> None:
        for plugin in self._plugins.values():
            plugin.close()
