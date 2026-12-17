from pc_daemon.models import Profile, ProfileData
from pc_daemon.services.config_store import ConfigStore
from pc_daemon.services.errors import ConfigConflict, ConfigEntity, ConfigRuleError, require
from pc_daemon.storage.repositories import profiles


class ProfileService:
    """Keeps at least one profile and exactly one default among them."""

    def __init__(self, store: ConfigStore) -> None:
        self._store = store

    def list_all(self) -> tuple[Profile, ...]:
        with self._store.read() as session:
            return profiles.list_all(session)

    def create(self, data: ProfileData) -> Profile:
        with self._store.write(ConfigConflict.RFID_UID_TAKEN) as session:
            if data.is_default:
                profiles.clear_default(session)
            return profiles.add(session, data)

    def update(self, profile_id: int, data: ProfileData) -> Profile:
        with self._store.write(ConfigConflict.RFID_UID_TAKEN) as session:
            current = require(profiles.get(session, profile_id), ConfigEntity.PROFILE)
            if current.is_default and not data.is_default:
                raise ConfigRuleError(
                    "Cannot unset default profile; mark another profile as default instead"
                )
            if data.is_default:
                profiles.clear_default(session)
            updated = profiles.update_by_id(session, profile_id, data)
            return require(updated, ConfigEntity.PROFILE)

    def delete(self, profile_id: int) -> None:
        with self._store.write() as session:
            if profiles.count(session) <= 1:
                raise ConfigRuleError("Cannot delete the last profile")
            profile = require(profiles.get(session, profile_id), ConfigEntity.PROFILE)
            profiles.delete(session, profile_id)
            if profile.is_default:
                profiles.promote_first(session)
