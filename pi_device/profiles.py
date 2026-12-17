import logging
from uuid import UUID

from pi_device.storage import PiDatabase, delete_profile, list_profiles, save_profile
from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import PiOwner, PiTopics
from shared.profile_protocol import (
    DEFAULT_PROFILE_ID,
    ActivateProfileCmd,
    DeleteProfileCmd,
    Profile,
    ProfileCommand,
    ProfilesPayload,
    SaveProfileCmd,
)
from shared.protocol import RfidPayload

logger = logging.getLogger(__name__)


class ProfileManager:
    """Keeps the profiles and knows which one is active; exactly one always is.

    The default profile cannot be deleted, so there is always one to go back to. Used only by the
    thread of the device.
    """

    def __init__(self, database: PiDatabase, publisher: MqttPublisher[PiOwner]) -> None:
        self._database = database
        self._publisher = publisher
        self._state = self._read(active_id=DEFAULT_PROFILE_ID)

    @property
    def active(self) -> Profile:
        return self._state.active

    def announce(self) -> None:
        self._publisher.publish(PiTopics.PROFILES, self._state)

    def scan(self, uid: str) -> Profile | None:
        """Switch to the profile of this card; return None if the card has no profile."""
        profile = next((p for p in self._state.profiles if p.rfid_uid == uid), None)
        is_rescan = profile is not None and profile.id == self._state.active_id
        # Also a card without a profile is reported, so it can be given one on the PC.
        self._publisher.publish(PiTopics.RFID, RfidPayload(uid=uid, is_rescan=is_rescan))
        if profile is not None and not is_rescan:
            self._activate(profile.id)
            self.announce()
        return profile

    def execute(self, command: ProfileCommand) -> None:
        """Do what the PC asks for; it learns from the announcement whether that worked."""
        match command:
            case SaveProfileCmd(profile=profile):
                self._save(profile)
            case DeleteProfileCmd(profile_id=profile_id):
                self._delete(profile_id)
            case ActivateProfileCmd(profile_id=profile_id):
                self._activate(profile_id)
        self.announce()

    def _save(self, profile: Profile) -> None:
        with self._database.transaction() as session:
            save_profile(session, profile)
        self._state = self._read(active_id=self._state.active_id)

    def _delete(self, profile_id: UUID) -> None:
        if profile_id == DEFAULT_PROFILE_ID:
            logger.warning("The default profile cannot be deleted")
            return
        with self._database.transaction() as session:
            delete_profile(session, profile_id)
        was_active = profile_id == self._state.active_id
        self._state = self._read(
            active_id=DEFAULT_PROFILE_ID if was_active else self._state.active_id
        )

    def _activate(self, profile_id: UUID) -> None:
        if any(profile.id == profile_id for profile in self._state.profiles):
            self._state = self._state.model_copy(update={"active_id": profile_id})
            logger.info("Switched profile to %s", self.active.name)
        else:
            logger.warning("There is no profile %s", profile_id)

    def _read(self, *, active_id: UUID) -> ProfilesPayload:
        with self._database.session() as session:
            return ProfilesPayload(profiles=list_profiles(session), active_id=active_id)
