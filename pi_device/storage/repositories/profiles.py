"""Queries about profiles; the caller owns the session and its transaction."""

from uuid import UUID

from sqlalchemy import delete as sa_delete
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from pi_device.storage.orm import ProfileORM
from shared.profile_protocol import DEFAULT_PROFILE_ID, Profile


def list_all(session: Session) -> tuple[Profile, ...]:
    """Return the default profile and then the others by name."""
    query = select(ProfileORM).order_by(ProfileORM.id != DEFAULT_PROFILE_ID, ProfileORM.name)
    return tuple(
        Profile(id=row.id, name=row.name, rfid_uid=row.rfid_uid) for row in session.scalars(query)
    )


def save(session: Session, profile: Profile) -> None:
    """Add a profile or replace the one with its id, taking its card from any other."""
    if profile.rfid_uid is not None:
        session.execute(
            update(ProfileORM)
            .where(ProfileORM.rfid_uid == profile.rfid_uid, ProfileORM.id != profile.id)
            .values(rfid_uid=None)
        )
    session.merge(ProfileORM(id=profile.id, name=profile.name, rfid_uid=profile.rfid_uid))
    session.flush()


def delete(session: Session, profile_id: UUID) -> None:
    session.execute(sa_delete(ProfileORM).where(ProfileORM.id == profile_id))
    session.flush()
