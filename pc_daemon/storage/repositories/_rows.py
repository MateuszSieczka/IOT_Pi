from sqlalchemy.orm import Session

from pc_daemon.storage.orm import Base


def delete_by_id(session: Session, entity: type[Base], entity_id: int) -> bool:
    """Delete one row; return False when it does not exist."""
    row = session.get(entity, entity_id)
    if row is None:
        return False
    session.delete(row)
    session.flush()
    return True
