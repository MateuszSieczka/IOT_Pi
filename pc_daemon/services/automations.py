from pc_daemon.models import Automation, AutomationData
from pc_daemon.services.config_store import ConfigStore
from pc_daemon.services.errors import ConfigConflict, ConfigEntity, ConfigNotFoundError, require
from pc_daemon.storage.repositories import automations


class AutomationService:
    """Manages macros triggered by entering, leaving or rescanning a profile."""

    def __init__(self, store: ConfigStore) -> None:
        self._store = store

    def list_all(self) -> tuple[Automation, ...]:
        with self._store.read() as session:
            return automations.list_all(session)

    def create(self, data: AutomationData) -> Automation:
        with self._store.write(ConfigConflict.UNKNOWN_PROFILE) as session:
            return automations.add(session, data)

    def update(self, automation_id: int, data: AutomationData) -> Automation:
        with self._store.write(ConfigConflict.UNKNOWN_PROFILE) as session:
            updated = automations.update_by_id(session, automation_id, data)
            return require(updated, ConfigEntity.AUTOMATION)

    def delete(self, automation_id: int) -> None:
        with self._store.write() as session:
            if not automations.delete(session, automation_id):
                raise ConfigNotFoundError(ConfigEntity.AUTOMATION)
