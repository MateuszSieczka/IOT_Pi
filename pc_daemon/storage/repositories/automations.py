from uuid import UUID

import sqlalchemy as sa
from sqlalchemy import select
from sqlalchemy.orm import Session

from pc_daemon.models import Automation, AutomationData, TriggerType
from pc_daemon.steps import dump_action_steps, parse_action_steps
from pc_daemon.storage.orm import AutomationORM
from pc_daemon.storage.repositories._rows import delete_by_id


def _to_automation(row: AutomationORM) -> Automation:
    return Automation(
        id=row.id,
        profile_id=row.profile_id,
        trigger=TriggerType(row.trigger),
        enabled=row.enabled,
        steps=parse_action_steps(row.steps),
    )


def list_all(session: Session) -> tuple[Automation, ...]:
    rows = session.scalars(select(AutomationORM).order_by(AutomationORM.id))
    return tuple(_to_automation(row) for row in rows)


def add(session: Session, data: AutomationData) -> Automation:
    row = AutomationORM(
        profile_id=data.profile_id,
        trigger=data.trigger.value,
        enabled=data.enabled,
        steps=dump_action_steps(data.steps),
    )
    session.add(row)
    session.flush()
    return _to_automation(row)


def update_by_id(session: Session, automation_id: int, data: AutomationData) -> Automation | None:
    row = session.get(AutomationORM, automation_id)
    if row is None:
        return None
    row.profile_id = data.profile_id
    row.trigger = data.trigger.value
    row.enabled = data.enabled
    row.steps = dump_action_steps(data.steps)
    session.flush()
    return _to_automation(row)


def delete(session: Session, automation_id: int) -> bool:
    return delete_by_id(session, AutomationORM, automation_id)


def delete_of_profile(session: Session, profile_id: UUID) -> None:
    session.execute(sa.delete(AutomationORM).where(AutomationORM.profile_id == profile_id))
