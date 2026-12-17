"""What Gizmo and the PC tell each other about the Spotify account, which lives on Gizmo."""

from enum import StrEnum
from typing import Annotated, Final, Literal, TypeAlias

from pydantic import AwareDatetime, Field, TypeAdapter

from shared.protocol import PayloadModel, StrictPayloadModel


class SpotifyAccountState(StrEnum):
    NOT_CONFIGURED = "not_configured"
    DISCONNECTED = "disconnected"
    LOGIN_EXPIRED = "login_expired"
    CONNECTED = "connected"


class SpotifyAccountPayload(PayloadModel):
    state: SpotifyAccountState
    client_id: str | None = None
    display_name: str | None = None
    login_valid_until: AwareDatetime | None = None
    simulated: bool = False


class SpotifyLoginPagePayload(PayloadModel):
    """Public part of a login started on Gizmo; only the PC has a browser to open its page.

    The secret behind code_challenge never leaves Gizmo, so the code that Spotify returns is
    useless to anyone else.
    """

    client_id: str
    state: str
    code_challenge: str
    scopes: tuple[str, ...]


class SpotifyLoginResultPayload(PayloadModel):
    """Outcome of the login with this state; error is None when the account is connected."""

    state: str
    error: str | None = None


class SpotifyLaunchPayload(PayloadModel):
    """Request to start the Spotify app on the PC."""


class SpotifyAccountAction(StrEnum):
    SET_CLIENT_ID = "set_client_id"
    CONNECT = "connect"
    FINISH_LOGIN = "finish_login"
    DISCONNECT = "disconnect"
    REMOVE = "remove"


class SpotifySetClientIdCmd(StrictPayloadModel):
    """Use another Spotify application; the current login does not work with it."""

    action: Literal[SpotifyAccountAction.SET_CLIENT_ID] = SpotifyAccountAction.SET_CLIENT_ID
    client_id: str | None


class SpotifyConnectCmd(StrictPayloadModel):
    action: Literal[SpotifyAccountAction.CONNECT] = SpotifyAccountAction.CONNECT


class SpotifyFinishLoginCmd(StrictPayloadModel):
    """What Spotify put in the address it redirected the browser to."""

    action: Literal[SpotifyAccountAction.FINISH_LOGIN] = SpotifyAccountAction.FINISH_LOGIN
    state: str
    redirect_uri: str
    code: str | None = Field(default=None, repr=False)
    error: str | None = None


class SpotifyDisconnectCmd(StrictPayloadModel):
    """Log out, keeping what Gizmo has learned about the account."""

    action: Literal[SpotifyAccountAction.DISCONNECT] = SpotifyAccountAction.DISCONNECT


class SpotifyRemoveAccountCmd(StrictPayloadModel):
    """Log out and delete everything stored about the account."""

    action: Literal[SpotifyAccountAction.REMOVE] = SpotifyAccountAction.REMOVE


SpotifyAccountCommand: TypeAlias = Annotated[
    SpotifySetClientIdCmd
    | SpotifyConnectCmd
    | SpotifyFinishLoginCmd
    | SpotifyDisconnectCmd
    | SpotifyRemoveAccountCmd,
    Field(discriminator="action"),
]

SPOTIFY_ACCOUNT_COMMAND_ADAPTER: Final[TypeAdapter[SpotifyAccountCommand]] = TypeAdapter(
    SpotifyAccountCommand
)
