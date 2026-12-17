import logging
from uuid import UUID

from pi_device.services import ProfileService
from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import PiOwner, PiTopics
from shared.profile_protocol import (
    DeleteProfileCmd,
    Profile,
    ProfileCommand,
    ProfilesPayload,
    SaveProfileCmd,
)
from shared.protocol import RfidPayload

logger = logging.getLogger(__name__)


class ProfileManager:
    """Tracks the active profile on Gizmo, reacts to RFID scans, and announces changes.

    The default profile cannot be deleted, so there is always one to go back to. Used only by the
    thread of the device.
    """

    def __init__(self, service: ProfileService, publisher: MqttPublisher[PiOwner]) -> None:
        self._service = service
        self._publisher = publisher
        items, default_id = self._service.load()
        self._state = ProfilesPayload(profiles=items, active_id=default_id, default_id=default_id)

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
        self.announce()

    def _save(self, profile: Profile) -> None:
        self._service.save(profile)
        self._state = self._reload(active_id=self._state.active_id)

    def _delete(self, profile_id: UUID) -> None:
        if not self._service.delete(profile_id):
            return
        was_active = profile_id == self._state.active_id
        self._state = self._reload(
            active_id=self._state.default_id if was_active else self._state.active_id
        )

    def _activate(self, profile_id: UUID) -> None:
        if any(profile.id == profile_id for profile in self._state.profiles):
            self._state = self._state.model_copy(update={"active_id": profile_id})
            logger.info("Switched profile to %s", self.active.name)
        else:
            logger.warning("There is no profile %s", profile_id)

    def _reload(self, *, active_id: UUID) -> ProfilesPayload:
        items, default_id = self._service.load()
        return ProfilesPayload(profiles=items, active_id=active_id, default_id=default_id)
