from uuid import UUID

from pc_daemon.profiles import RemoteProfiles
from pc_daemon.services.config_store import ConfigStore
from pc_daemon.services.errors import ConfigRuleError
from pc_daemon.storage.repositories import automations, mappings
from shared.profile_protocol import DEFAULT_PROFILE_ID, Profile, ProfilesPayload


class ProfileService:
    """Manages profiles on Gizmo together with what this computer keeps for them."""

    def __init__(self, store: ConfigStore, remote: RemoteProfiles) -> None:
        self._store = store
        self._remote = remote

    def get(self) -> ProfilesPayload | None:
        """Return the profiles, or None if Gizmo has not been heard yet."""
        return self._remote.get()

    def save(self, profile: Profile) -> None:
        self._remote.save(profile)

    def activate(self, profile_id: UUID) -> None:
        self._remote.activate(profile_id)

    def delete(self, profile_id: UUID) -> None:
        """Delete a profile with its macros, or only the macros if Gizmo has no such profile.

        Gizmo goes first. If anything fails later, the macros that stay never run, because
        their profile cannot be active, and deleting can be repeated.
        """
        if profile_id == DEFAULT_PROFILE_ID:
            raise ConfigRuleError("Cannot delete the default profile")
        self._remote.delete(profile_id)
        with self._store.write() as session:
            mappings.delete_of_profile(session, profile_id)
            automations.delete_of_profile(session, profile_id)
