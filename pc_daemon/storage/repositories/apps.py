from sqlalchemy import select
from sqlalchemy.orm import Session

from pc_daemon.models import AppConfig, AppData
from pc_daemon.storage.orm import AppORM
from pc_daemon.storage.repositories._rows import delete_by_id


def _to_app(row: AppORM) -> AppConfig:
    return AppConfig(
        id=row.id, process_name=row.process_name.lower(), display_name=row.display_name
    )


def list_all(session: Session) -> tuple[AppConfig, ...]:
    return tuple(_to_app(row) for row in session.scalars(select(AppORM).order_by(AppORM.id)))


def get(session: Session, app_id: int) -> AppConfig | None:
    row = session.get(AppORM, app_id)
    return _to_app(row) if row is not None else None


def add(session: Session, data: AppData) -> AppConfig:
    row = AppORM(process_name=data.process_name, display_name=data.display_name)
    session.add(row)
    session.flush()
    return _to_app(row)


def update_by_id(session: Session, app_id: int, data: AppData) -> AppConfig | None:
    row = session.get(AppORM, app_id)
    if row is None:
        return None
    row.process_name = data.process_name
    row.display_name = data.display_name
    session.flush()
    return _to_app(row)


def delete(session: Session, app_id: int) -> bool:
    return delete_by_id(session, AppORM, app_id)
