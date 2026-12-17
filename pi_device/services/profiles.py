import logging
from uuid import UUID

from pi_device.storage import PiDatabase
from pi_device.storage.repositories import profiles
from shared.profile_protocol import DEFAULT_PROFILE_ID, Profile

logger = logging.getLogger(__name__)


class ProfileService:
    """Persists Gizmo's profiles and enforces their invariants."""

    def __init__(self, database: PiDatabase) -> None:
        self._database = database

    def list_all(self) -> tuple[Profile, ...]:
        with self._database.session() as session:
            return profiles.list_all(session)

    def save(self, profile: Profile) -> None:
        with self._database.transaction() as session:
            profiles.save(session, profile)

    def delete(self, profile_id: UUID) -> bool:
        """Delete a profile; refuse to delete the default one and return False."""
        if profile_id == DEFAULT_PROFILE_ID:
            logger.warning("The default profile cannot be deleted")
            return False
        with self._database.transaction() as session:
            profiles.delete(session, profile_id)
        return True
