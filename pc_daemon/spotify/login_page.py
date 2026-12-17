from typing import Final
from urllib.parse import urlencode

from shared.spotify_protocol import SpotifyLoginPagePayload

AUTHORIZE_URL: Final[str] = "https://accounts.spotify.com/authorize"


def login_page_url(page: SpotifyLoginPagePayload, redirect_uri: str) -> str:
    """Return the address where the user lets Gizmo use their account (OAuth 2.0 with PKCE).

    The host is fixed here, so nothing that arrives over MQTT can open another website.
    """
    query = {
        "client_id": page.client_id,
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "state": page.state,
        "scope": " ".join(page.scopes),
        "code_challenge_method": "S256",
        "code_challenge": page.code_challenge,
    }
    return f"{AUTHORIZE_URL}?{urlencode(query)}"
