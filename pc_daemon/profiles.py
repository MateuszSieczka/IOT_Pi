import threading
from collections.abc import Callable
from typing import Any, Final
from uuid import UUID

from pc_daemon.errors import ConflictError
from shared.mqtt_client import MqttPublisher, MqttRoute
from shared.mqtt_topics import PcOwner, PcTopics, PiTopics
from shared.profile_protocol import (
    ActivateProfileCmd,
    DeleteProfileCmd,
    Profile,
    ProfileCommand,
    ProfilesPayload,
    SaveProfileCmd,
)

ANSWER_TIMEOUT_S: Final[float] = 5.0


class GizmoUnreachableError(ConflictError):
    """The profiles cannot be changed, because Gizmo does not answer."""


class RemoteProfiles:
    """The profiles, which live on Gizmo, as seen and changed from this computer.

    A change is done when Gizmo announces profiles that include it. No separate answer is needed,
    and nothing kept here can differ from what is on Gizmo.
    """

    def __init__(
        self,
        *,
        publisher: MqttPublisher[PcOwner],
        is_gizmo_online: Callable[[], bool],
        on_change: Callable[[ProfilesPayload], None],
        answer_timeout_s: float = ANSWER_TIMEOUT_S,
    ) -> None:
        self._publisher = publisher
        self._is_gizmo_online = is_gizmo_online
        self._on_change = on_change
        self._answer_timeout_s = answer_timeout_s

        self._announcement = threading.Condition()
        self._announced: ProfilesPayload | None = None

    def routes(self) -> tuple[MqttRoute[Any], ...]:
        return (MqttRoute(PiTopics.PROFILES, self._handle_profiles),)

    def get(self) -> ProfilesPayload | None:
        """Return what Gizmo announced last, or None if it has not been heard yet."""
        with self._announcement:
            return self._announced

    def save(self, profile: Profile) -> None:
        """Create the profile, or replace the one with its id."""
        self._change(SaveProfileCmd(profile=profile), lambda now: profile in now.profiles)

    def delete(self, profile_id: UUID) -> None:
        self._change(
            DeleteProfileCmd(profile_id=profile_id),
            lambda now: all(profile.id != profile_id for profile in now.profiles),
        )

    def activate(self, profile_id: UUID) -> None:
        self._change(
            ActivateProfileCmd(profile_id=profile_id), lambda now: now.active_id == profile_id
        )

    def _change(self, command: ProfileCommand, is_done: Callable[[ProfilesPayload], bool]) -> None:
        if not self._is_gizmo_online():
            raise GizmoUnreachableError("Gizmo is offline")
        self._publisher.publish(PcTopics.PROFILE_CMD, command)
        with self._announcement:
            if not self._announcement.wait_for(
                lambda: self._announced is not None and is_done(self._announced),
                timeout=self._answer_timeout_s,
            ):
                raise GizmoUnreachableError("Gizmo did not answer, try again")

    def _handle_profiles(self, profiles: ProfilesPayload) -> None:
        with self._announcement:
            self._announced = profiles
            self._announcement.notify_all()
        self._on_change(profiles)
