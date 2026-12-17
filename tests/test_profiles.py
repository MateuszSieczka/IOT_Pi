"""Profiles kept on Gizmo and changed by the PC."""

from uuid import uuid4

import pytest
from fake_mqtt import RecordingPublisher

from pi_device.profiles import ProfileManager
from pi_device.services import ProfileService
from pi_device.storage import PiDatabase
from shared.mqtt_topics import PiOwner, PiTopics
from shared.profile_protocol import (
    DeleteProfileCmd,
    Profile,
    ProfilesPayload,
    SaveProfileCmd,
)
from shared.profile_seed import DEFAULT_SEED_PROFILE_ID, WORK_SEED_PROFILE_ID

DEFAULT = Profile(id=DEFAULT_SEED_PROFILE_ID, name="Default", rfid_uid="SIM-DEFAULT")
WORK = Profile(id=WORK_SEED_PROFILE_ID, name="Work", rfid_uid="SIM-WORK")


class Profiles:
    """Profiles after a start of Gizmo, with what the PC was told about them."""

    def __init__(self, database: PiDatabase) -> None:
        self._publisher = RecordingPublisher[PiOwner]()
        self.manager = ProfileManager(ProfileService(database), self._publisher)

    def announced(self) -> ProfilesPayload:
        return self._publisher.sent(PiTopics.PROFILES)[-1]


@pytest.fixture
def profiles(pi_database: PiDatabase) -> Profiles:
    return Profiles(pi_database)


def test_saved_profile_survives_a_restart(profiles: Profiles, pi_database: PiDatabase) -> None:
    gaming = Profile(id=uuid4(), name="Gaming", rfid_uid="AA-BB")
    renamed = DEFAULT.model_copy(update={"name": "Home", "rfid_uid": None})
    for profile in (gaming, renamed):
        profiles.manager.execute(SaveProfileCmd(profile=profile))

    restarted = Profiles(pi_database)
    restarted.manager.announce()
    assert restarted.announced() == profiles.announced()
    assert restarted.announced() == ProfilesPayload(
        profiles=(renamed, gaming, WORK),
        active_id=DEFAULT_SEED_PROFILE_ID,
        default_id=DEFAULT_SEED_PROFILE_ID,
    )


def test_card_moves_to_the_profile_it_is_given_to(profiles: Profiles) -> None:
    with_card_of_work = DEFAULT.model_copy(update={"rfid_uid": WORK.rfid_uid})
    profiles.manager.execute(SaveProfileCmd(profile=with_card_of_work))
    without_card = WORK.model_copy(update={"rfid_uid": None})
    assert profiles.announced().profiles == (with_card_of_work, without_card)
    assert profiles.manager.scan("SIM-WORK") == with_card_of_work


def test_default_profile_is_always_there_to_go_back_to(profiles: Profiles) -> None:
    assert profiles.manager.scan("SIM-WORK") == WORK
    assert profiles.manager.active == WORK
    profiles.manager.execute(DeleteProfileCmd(profile_id=WORK_SEED_PROFILE_ID))
    profiles.manager.execute(DeleteProfileCmd(profile_id=DEFAULT_SEED_PROFILE_ID))
    assert profiles.manager.scan("SIM-WORK") is None
    assert profiles.announced() == ProfilesPayload(
        profiles=(DEFAULT,),
        active_id=DEFAULT_SEED_PROFILE_ID,
        default_id=DEFAULT_SEED_PROFILE_ID,
    )
