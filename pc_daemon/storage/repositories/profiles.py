from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from pc_daemon.models import Profile, ProfileData
from pc_daemon.storage.orm import ProfileORM
from pc_daemon.storage.repositories._rows import delete_by_id


def _to_profile(row: ProfileORM) -> Profile:
    return Profile(id=row.id, name=row.name, rfid_uid=row.rfid_uid, is_default=row.is_default)


def list_all(session: Session) -> tuple[Profile, ...]:
    rows = session.scalars(select(ProfileORM).order_by(ProfileORM.id))
    return tuple(_to_profile(row) for row in rows)


def get(session: Session, profile_id: int) -> Profile | None:
    row = session.get(ProfileORM, profile_id)
    return _to_profile(row) if row is not None else None


def count(session: Session) -> int:
    return session.scalar(select(func.count(ProfileORM.id))) or 0


def add(session: Session, data: ProfileData) -> Profile:
    row = ProfileORM(name=data.name, rfid_uid=data.rfid_uid, is_default=data.is_default)
    session.add(row)
    session.flush()
    return _to_profile(row)


def update_by_id(session: Session, profile_id: int, data: ProfileData) -> Profile | None:
    row = session.get(ProfileORM, profile_id)
    if row is None:
        return None
    row.name = data.name
    row.rfid_uid = data.rfid_uid
    row.is_default = data.is_default
    session.flush()
    return _to_profile(row)


def clear_default(session: Session) -> None:
    session.execute(update(ProfileORM).values(is_default=False))


def promote_first(session: Session) -> None:
    """Mark the oldest remaining profile as default."""
    first = session.scalars(select(ProfileORM).order_by(ProfileORM.id).limit(1)).one()
    first.is_default = True
    session.flush()


def delete(session: Session, profile_id: int) -> bool:
    return delete_by_id(session, ProfileORM, profile_id)
