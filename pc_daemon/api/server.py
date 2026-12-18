import asyncio
import socket
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Final

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from pc_daemon.api.deps import ApiDeps
from pc_daemon.api.errors import register_error_handlers
from pc_daemon.api.local_only import allow_only_local_pages
from pc_daemon.api.routes import create_router
from pc_daemon.paths import web_ui_dist_dir
from pc_daemon.version import get_app_version
from shared.threads import THREAD_STOP_TIMEOUT_S

DEFAULT_STATIC_DIR: Final[Path] = web_ui_dist_dir()


def create_app(deps: ApiDeps, static_dir: Path | None = DEFAULT_STATIC_DIR) -> FastAPI:
    """Build the FastAPI application serving OpenAPI /api routes and built React UI."""

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        deps.ws_hub.bind_loop(asyncio.get_running_loop())
        yield

    app = FastAPI(title="Gizmo PC Daemon API", version=get_app_version(), lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    allow_only_local_pages(app)
    register_error_handlers(app)
    app.include_router(create_router(deps))

    if static_dir is not None and (static_dir / "index.html").is_file():
        assets_dir = static_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        index_file = static_dir / "index.html"

        @app.get("/", include_in_schema=False)
        def serve_index() -> FileResponse:
            return FileResponse(index_file)

        favicon_file = static_dir / "favicon.svg"
        if favicon_file.is_file():

            @app.get("/favicon.svg", include_in_schema=False)
            def serve_favicon() -> FileResponse:
                return FileResponse(favicon_file, media_type="image/svg+xml")
    else:

        @app.get("/", include_in_schema=False)
        def serve_placeholder() -> HTMLResponse:
            return HTMLResponse(
                "<h3>Gizmo API running</h3>"
                "<p>OpenAPI docs: <a href='/docs'>/docs</a></p>"
                "<p>Build web UI: "
                "<code>cd web_ui &amp;&amp; npm install &amp;&amp; npm run build</code></p>"
            )

    return app


class ApiServer:
    """Runs FastAPI/uvicorn in a daemon thread alongside the Windows tray loop.

    The listener is already open, so a browser that connects too early waits instead of failing.
    """

    def __init__(self, app: FastAPI, listener: socket.socket) -> None:
        # log_config=None avoids uvicorn calling sys.stdout.isatty() under pythonw.exe.
        # access_log=False keeps one-time codes from the Spotify login redirect out of the log file.
        config = uvicorn.Config(
            app, log_config=None, access_log=False, timeout_graceful_shutdown=1
        )
        self._server = uvicorn.Server(config)
        self._listener = listener
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self._server.run,
            kwargs={"sockets": [self._listener]},
            name="gizmo-api",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._server.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=THREAD_STOP_TIMEOUT_S)
