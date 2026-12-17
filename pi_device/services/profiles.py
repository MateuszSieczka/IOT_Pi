import logging
from uuid import UUID

from pi_device.storage import PiDatabase
from pi_device.storage.repositories import profiles
from shared.profile_protocol import Profile

logger = logging.getLogger(__name__)


class ProfileService:
    """Persists Gizmo's profiles and enforces their invariants."""

    def __init__(self, database: PiDatabase) -> None:
        self._database = database

    def load(self) -> tuple[tuple[Profile, ...], UUID]:
        """Return all profiles together with the id of the default one."""
        with self._database.session() as session:
            return profiles.list_all(session), profiles.get_default_id(session)

    def save(self, profile: Profile) -> None:
        with self._database.transaction() as session:
            profiles.save(session, profile)

    def delete(self, profile_id: UUID) -> bool:
        """Delete a profile; refuse to delete the default one and return False."""
        with self._database.transaction() as session:
            if profiles.is_default(session, profile_id):
                logger.warning("The default profile cannot be deleted")
                return False
            profiles.delete(session, profile_id)
        return True
