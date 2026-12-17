from html import escape
from string import Template
from typing import Final

from fastapi import APIRouter, status
from fastapi.responses import HTMLResponse

from pc_daemon.api.deps import ApiDeps
from pc_daemon.paths import templates_dir
from pc_daemon.spotify.account import SpotifyAccountError
from shared.spotify_protocol import SpotifyAccountPayload

# Read at startup, so a page missing from a packaged build is noticed immediately.
_RESULT_PAGE: Final[Template] = Template(
    (templates_dir() / "spotify_login.html").read_text(encoding="utf-8")
)


def register_spotify_routes(router: APIRouter, deps: ApiDeps) -> None:
    @router.get("/spotify/account", response_model=SpotifyAccountPayload | None)
    def get_spotify_account() -> SpotifyAccountPayload | None:
        return deps.spotify.get()

    @router.post("/spotify/login", status_code=status.HTTP_204_NO_CONTENT)
    def open_spotify_login() -> None:
        deps.spotify.connect()

    @router.delete("/spotify/login", status_code=status.HTTP_204_NO_CONTENT)
    def disconnect_spotify() -> None:
        deps.spotify.disconnect()

    @router.delete("/spotify/account", status_code=status.HTTP_204_NO_CONTENT)
    def remove_spotify_account() -> None:
        deps.spotify.remove()

    @router.get("/spotify/callback", include_in_schema=False)
    def finish_spotify_login(
        state: str = "", code: str | None = None, error: str | None = None
    ) -> HTMLResponse:
        try:
            deps.spotify.finish_login(state=state, code=code, error=error)
        except SpotifyAccountError as exc:
            return _result_page("Spotify is not connected", str(exc), status.HTTP_409_CONFLICT)
        return _result_page("Spotify connected", "You can close this tab.", status.HTTP_200_OK)


def _result_page(title: str, details: str, status_code: int) -> HTMLResponse:
    page = _RESULT_PAGE.substitute(title=escape(title), details=escape(details))
    return HTMLResponse(page, status_code=status_code)
