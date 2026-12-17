from uuid import UUID

from pc_daemon.models import Mapping, MappingData
from pc_daemon.services.config_store import ConfigStore
from pc_daemon.services.errors import ConfigConflict, ConfigEntity, ConfigNotFoundError, require
from pc_daemon.storage.repositories import mappings


class MappingService:
    """Manages button and encoder macros assigned to a profile and app."""

    def __init__(self, store: ConfigStore) -> None:
        self._store = store

    def list_all(
        self, *, profile_id: UUID | None = None, app_id: int | None = None
    ) -> tuple[Mapping, ...]:
        with self._store.read() as session:
            return mappings.list_all(session, profile_id=profile_id, app_id=app_id)

    def create(self, data: MappingData) -> Mapping:
        with self._store.write(ConfigConflict.MAPPING_CREATE) as session:
            return mappings.add(session, data)

    def update(self, mapping_id: int, data: MappingData) -> Mapping:
        with self._store.write(ConfigConflict.MAPPING_UPDATE) as session:
            updated = mappings.update_by_id(session, mapping_id, data)
            return require(updated, ConfigEntity.MAPPING)

    def delete(self, mapping_id: int) -> None:
        with self._store.write() as session:
            if not mappings.delete(session, mapping_id):
                raise ConfigNotFoundError(ConfigEntity.MAPPING)
