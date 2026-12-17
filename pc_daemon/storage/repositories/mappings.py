from uuid import UUID

import sqlalchemy as sa
from sqlalchemy import select
from sqlalchemy.orm import Session

from pc_daemon.models import Mapping, MappingData
from pc_daemon.steps import dump_action_steps, parse_action_steps
from pc_daemon.storage.orm import MappingORM
from pc_daemon.storage.repositories._rows import delete_by_id
from shared.controls import MappingSlot


def _to_mapping(row: MappingORM) -> Mapping:
    return Mapping(
        id=row.id,
        profile_id=row.profile_id,
        app_id=row.app_id,
        slot=MappingSlot(row.slot),
        label=row.label,
        steps=parse_action_steps(row.steps),
    )


def list_all(
    session: Session, *, profile_id: UUID | None = None, app_id: int | None = None
) -> tuple[Mapping, ...]:
    stmt = select(MappingORM).order_by(MappingORM.id)
    if profile_id is not None:
        stmt = stmt.where(MappingORM.profile_id == profile_id)
    if app_id is not None:
        stmt = stmt.where(MappingORM.app_id == app_id)
    return tuple(_to_mapping(row) for row in session.scalars(stmt))


def add(session: Session, data: MappingData) -> Mapping:
    row = MappingORM(
        profile_id=data.profile_id,
        app_id=data.app_id,
        slot=data.slot.value,
        label=data.label,
        steps=dump_action_steps(data.steps),
    )
    session.add(row)
    session.flush()
    return _to_mapping(row)


def update_by_id(session: Session, mapping_id: int, data: MappingData) -> Mapping | None:
    row = session.get(MappingORM, mapping_id)
    if row is None:
        return None
    row.profile_id = data.profile_id
    row.app_id = data.app_id
    row.slot = data.slot.value
    row.label = data.label
    row.steps = dump_action_steps(data.steps)
    session.flush()
    return _to_mapping(row)


def delete(session: Session, mapping_id: int) -> bool:
    return delete_by_id(session, MappingORM, mapping_id)


def delete_of_profile(session: Session, profile_id: UUID) -> None:
    session.execute(sa.delete(MappingORM).where(MappingORM.profile_id == profile_id))
