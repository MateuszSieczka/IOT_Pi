import asyncio
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect

from pc_daemon.models import WsEventType


class WsHub:
    """Thread-safe WebSocket broadcaster for live daemon events."""

    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._tasks: set[asyncio.Task[None]] = set()
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self._clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self._clients.discard(ws)

    def publish_threadsafe(self, event: WsEventType, data: dict[str, Any]) -> None:
        if self._loop is None or self._loop.is_closed():
            return
        self._loop.call_soon_threadsafe(
            self._schedule_broadcast,
            {"event": event.value, "data": data},
        )

    def _schedule_broadcast(self, message: dict[str, Any]) -> None:
        if not self._clients:
            return
        task = asyncio.create_task(self._broadcast(message))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _broadcast(self, message: dict[str, Any]) -> None:
        dead: list[WebSocket] = []
        for ws in tuple(self._clients):
            try:
                await ws.send_json(message)
            except (WebSocketDisconnect, RuntimeError, OSError):
                dead.append(ws)
        for ws in dead:
            self._clients.discard(ws)
