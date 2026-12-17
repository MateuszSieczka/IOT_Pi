from datetime import datetime
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field


class SpotifyCredentials(BaseModel):
    """Everything needed to act for a logged-in account after a restart."""

    model_config = ConfigDict(frozen=True)

    client_id: str
    refresh_token: str = Field(repr=False)
    authorized_at: datetime
    user_id: str
    display_name: str


class CredentialStore(Protocol):
    """Place for the login that the operating system protects for the current user."""

    def load(self) -> SpotifyCredentials | None: ...

    def save(self, credentials: SpotifyCredentials) -> None: ...

    def delete(self) -> None: ...
