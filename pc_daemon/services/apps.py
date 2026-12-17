from pc_daemon.models import GLOBAL_APP_PROCESS, AppConfig, AppData
from pc_daemon.services.config_store import ConfigStore
from pc_daemon.services.errors import ConfigConflict, ConfigEntity, ConfigRuleError, require
from pc_daemon.storage.repositories import apps


class AppService:
    """Manages known Windows apps and protects the global '*' fallback."""

    def __init__(self, store: ConfigStore) -> None:
        self._store = store

    def list_all(self) -> tuple[AppConfig, ...]:
        with self._store.read() as session:
            return apps.list_all(session)

    def create(self, data: AppData) -> AppConfig:
        with self._store.write(ConfigConflict.APP_EXISTS) as session:
            return apps.add(session, data)

    def delete(self, app_id: int) -> None:
        with self._store.write() as session:
            app = require(apps.get(session, app_id), ConfigEntity.APP)
            if app.process_name == GLOBAL_APP_PROCESS:
                raise ConfigRuleError("Cannot delete global '*' app")
            apps.delete(session, app_id)
