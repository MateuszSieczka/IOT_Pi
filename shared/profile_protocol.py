"""Profiles, which live on Gizmo: what it announces and what the PC may ask it to change."""

from enum import StrEnum
from typing import Annotated, Final, Literal, TypeAlias
from uuid import UUID

from pydantic import Field, TypeAdapter

from shared.protocol import PayloadModel, StrictPayloadModel

PROFILE_NAME_MAX_LENGTH: Final[int] = 64
RFID_UID_MAX_LENGTH: Final[int] = 64


class Profile(PayloadModel):
    """What Gizmo is used for at the moment; programs attach their own settings to its id.

    The id never changes, unlike the name and the card.
    """

    id: UUID
    name: str = Field(min_length=1, max_length=PROFILE_NAME_MAX_LENGTH)
    rfid_uid: str | None = Field(default=None, min_length=1, max_length=RFID_UID_MAX_LENGTH)


class ProfilesPayload(PayloadModel):
    """All profiles at once, so a lost or late message never leaves anyone with half a change."""

    profiles: tuple[Profile, ...]
    active_id: UUID
    default_id: UUID

    @property
    def active(self) -> Profile:
        return next(profile for profile in self.profiles if profile.id == self.active_id)

    @property
    def default(self) -> Profile:
        return next(profile for profile in self.profiles if profile.id == self.default_id)


class ProfileAction(StrEnum):
    SAVE = "save"
    DELETE = "delete"


class SaveProfileCmd(StrictPayloadModel):
    """Create a profile or replace the one with its id; its card stops belonging to any other."""

    action: Literal[ProfileAction.SAVE] = ProfileAction.SAVE
    profile: Profile


class DeleteProfileCmd(StrictPayloadModel):
    """Delete the profile with this id from Gizmo."""

    action: Literal[ProfileAction.DELETE] = ProfileAction.DELETE
    profile_id: UUID


ProfileCommand: TypeAlias = Annotated[
    SaveProfileCmd | DeleteProfileCmd,
    Field(discriminator="action"),
]

PROFILE_COMMAND_ADAPTER: Final[TypeAdapter[ProfileCommand]] = TypeAdapter(ProfileCommand)
