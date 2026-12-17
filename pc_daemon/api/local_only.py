"""Keeps web pages from outside this computer away from the API.

The API listens only on this computer, but so does the browser, and any page open in it may send
requests to a local address. The browser always adds which page they come from.
"""

from typing import Final
from urllib.parse import urlsplit

from fastapi import FastAPI, status
from starlette.datastructures import Headers
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

LOCAL_HOSTS: Final[tuple[str, ...]] = ("127.0.0.1", "localhost")


class LocalOriginMiddleware:
    """Refuses requests and WebSockets opened by pages of other sites."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] in ("http", "websocket"):
            origin = Headers(scope=scope).get("origin")
            if origin is not None and urlsplit(origin).hostname not in LOCAL_HOSTS:
                refusal = PlainTextResponse(
                    "Only local pages may use Gizmo", status_code=status.HTTP_403_FORBIDDEN
                )
                await refusal(scope, receive, send)
                return
        await self._app(scope, receive, send)


def allow_only_local_pages(app: FastAPI) -> None:
    app.add_middleware(LocalOriginMiddleware)
    # A foreign site can make its own name lead to this computer, and then its pages count as
    # local ones; the name is still visible in the Host header.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(LOCAL_HOSTS))
