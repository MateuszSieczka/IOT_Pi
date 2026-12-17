"""Queries about profiles; the caller owns the session and its transaction."""

from uuid import UUID

from sqlalchemy import delete as sa_delete
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from pi_device.storage.orm import ProfileORM
from shared.profile_protocol import Profile


def list_all(session: Session) -> tuple[Profile, ...]:
    """Return the default profile and then the others by name."""
    query = select(ProfileORM).order_by(ProfileORM.is_default.desc(), ProfileORM.name)
    return tuple(
        Profile(id=row.id, name=row.name, rfid_uid=row.rfid_uid) for row in session.scalars(query)
    )


def get_default_id(session: Session) -> UUID:
    query = select(ProfileORM.id).where(ProfileORM.is_default.is_(True))
    return session.execute(query).scalar_one()


def is_default(session: Session, profile_id: UUID) -> bool:
    return bool(session.scalar(select(ProfileORM.is_default).where(ProfileORM.id == profile_id)))


def save(session: Session, profile: Profile) -> None:
    """Add a profile or replace the one with its id, taking its card from any other."""
    if profile.rfid_uid is not None:
        session.execute(
            update(ProfileORM)
            .where(ProfileORM.rfid_uid == profile.rfid_uid, ProfileORM.id != profile.id)
            .values(rfid_uid=None)
        )
    existing = session.get(ProfileORM, profile.id)
    if existing is not None:
        existing.name = profile.name
        existing.rfid_uid = profile.rfid_uid
    else:
        session.add(
            ProfileORM(
                id=profile.id, name=profile.name, rfid_uid=profile.rfid_uid, is_default=False
            )
        )
    session.flush()


def delete(session: Session, profile_id: UUID) -> None:
    session.execute(sa_delete(ProfileORM).where(ProfileORM.id == profile_id))
    session.flush()
