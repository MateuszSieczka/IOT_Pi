"""Profiles on Gizmo and macros on the PC, linked by serialized MQTT payloads."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from fake_apps import GREEN
from fake_gizmo import Gizmo
from fake_mqtt import RecordingPublisher, Wire
from fake_pc import Pc
from httpx import Response

from pc_daemon.steps import KeyboardTapStep, TapParams
from pi_device.device import MqttLinkEvent
from pi_device.input_events import RfidEvent
from pi_device.storage import PiDatabase
from shared.mqtt_topics import PiOwner, PiTopics
from shared.profile_seed import DEFAULT_SEED_PROFILE_ID, WORK_SEED_PROFILE_ID
from shared.protocol import DeviceStatus, StatusPayload

TAP_X = KeyboardTapStep(params=TapParams(key="x"))


class Devices:
    """The whole Gizmo without hardware and the whole PC program without Windows."""

    def __init__(self, data_dir: Path) -> None:
        self._data_dir = data_dir
        self._databases: list[PiDatabase] = []
        self.pc = Pc(data_dir, publisher=Wire(lambda: self.gizmo.routes()))
        self.gizmo = self.start_gizmo("first")

    def start_gizmo(self, name: str) -> Gizmo:
        """Turn on a Gizmo that keeps its data under this name."""
        database = PiDatabase(self._data_dir / f"{name}.db")
        database.migrate()
        self._databases.append(database)
        self.gizmo = Gizmo(database, publisher=Wire[PiOwner](self.pc.routes))
        self.pc.receive(PiTopics.STATUS, StatusPayload(status=DeviceStatus.ONLINE))
        self.gizmo.device.handle_event(MqttLinkEvent(connected=True))
        self.gizmo.turn_on_pc()
        return self.gizmo

    def save_profile(self, profile_id: str, name: str, card: str) -> None:
        body = {"name": name, "rfid_uid": card}
        response = self.pc.api.put(f"/api/profiles/{profile_id}", json=body)
        assert response.json() == {"id": profile_id, **body}

    def profiles(self) -> list[str]:
        return [profile["name"] for profile in self.pc.get("/api/profiles")["profiles"]]

    def add_macro(self, profile_id: str) -> None:
        """Make the green button and entering the profile press X."""
        steps = [TAP_X.model_dump(mode="json")]
        mapping = {"profile_id": profile_id, "app_id": 1, "slot": "green:short", "steps": steps}
        assert self.pc.api.post("/api/mappings", json=mapping).status_code == 201
        automation = {"profile_id": profile_id, "trigger": "profile:enter", "steps": steps}
        assert self.pc.api.post("/api/automations", json=automation).status_code == 201

    def macros_of(self, profile_id: str) -> tuple[int, int]:
        """Return numbers of the mappings and automations that belong to a profile."""

        def count(rows: list[dict[str, Any]]) -> int:
            return sum(row["profile_id"] == profile_id for row in rows)

        return count(self.pc.get("/api/mappings")), count(self.pc.get("/api/automations"))

    def close(self) -> None:
        self.pc.close()
        for database in self._databases:
            database.close()


@pytest.fixture
def devices(tmp_path: Path) -> Iterator[Devices]:
    pair = Devices(tmp_path)
    with pair.pc.api:
        yield pair
    pair.close()


def _refusal(response: Response) -> tuple[int, str]:
    return response.status_code, response.json()["detail"]


def test_profile_from_creation_to_deletion(devices: Devices) -> None:
    gaming = str(uuid4())
    devices.save_profile(gaming, "Gaming", card="AA-BB")
    devices.add_macro(gaming)
    devices.pc.reload()
    assert devices.profiles() == ["Default", "Gaming", "Work"]

    devices.gizmo.use(RfidEvent("AA-BB"))
    devices.pc.dispatcher.wait_idle()
    assert devices.pc.keyboard.steps == [TAP_X]
    devices.gizmo.use(GREEN)
    devices.pc.dispatcher.wait_idle()
    assert devices.pc.keyboard.steps == [TAP_X, TAP_X]

    # The card of the active profile is given back to Default
    devices.save_profile(str(DEFAULT_SEED_PROFILE_ID), "Default", card="AA-BB")
    devices.gizmo.use(RfidEvent("AA-BB"))
    assert devices.gizmo.profile() == "Default"
    devices.save_profile(gaming, "Gaming", card="CC-DD")
    devices.gizmo.use(RfidEvent("CC-DD"))
    assert devices.gizmo.profile() == "Gaming"

    others = devices.macros_of(str(WORK_SEED_PROFILE_ID))
    assert devices.pc.api.delete(f"/api/profiles/{gaming}").status_code == 204
    assert devices.profiles() == ["Default", "Work"]
    assert devices.macros_of(gaming) == (0, 0)
    assert devices.macros_of(str(WORK_SEED_PROFILE_ID)) == others
    assert devices.gizmo.profile() == devices.pc.get("/api/status")["active_profile"] == "Default"


def test_macros_outlive_gizmo_and_work_again_with_a_restored_profile(devices: Devices) -> None:
    gaming, reading = str(uuid4()), str(uuid4())
    for profile_id, card in ((gaming, "CARD-1"), (reading, "CARD-2")):
        devices.save_profile(profile_id, "Lost", card=card)
        devices.add_macro(profile_id)

    devices.start_gizmo("replacement")
    assert devices.profiles() == ["Default", "Work"]
    assert devices.macros_of(gaming) == devices.macros_of(reading) == (1, 1)

    devices.save_profile(gaming, "Gaming", card="CARD-1")
    devices.pc.reload()
    devices.gizmo.use(RfidEvent("CARD-1"))
    devices.pc.dispatcher.wait_idle()
    devices.gizmo.use(GREEN)
    devices.pc.dispatcher.wait_idle()
    assert devices.pc.keyboard.steps == [TAP_X, TAP_X]

    # Macros that nobody wants back can be removed, although Gizmo has no such profile
    assert devices.pc.api.delete(f"/api/profiles/{reading}").status_code == 204
    assert devices.macros_of(reading) == (0, 0)


def test_default_profile_cannot_be_deleted(devices: Devices) -> None:
    default_id = devices.pc.get("/api/profiles")["default_id"]
    assert default_id == str(DEFAULT_SEED_PROFILE_ID)
    before = devices.macros_of(default_id)
    refused = devices.pc.api.delete(f"/api/profiles/{default_id}")
    assert _refusal(refused) == (400, "Cannot delete the default profile")
    assert devices.macros_of(default_id) == before


def test_profile_requires_an_rfid_card(devices: Devices) -> None:
    for body in ({"name": "NoCard"}, {"name": "EmptyCard", "rfid_uid": "   "}):
        assert devices.pc.api.put(f"/api/profiles/{uuid4()}", json=body).status_code == 422


def test_nothing_changes_when_gizmo_does_not_answer(tmp_path: Path) -> None:
    pc = Pc(tmp_path, publisher=RecordingPublisher())
    url = f"/api/profiles/{uuid4()}"
    with pc.api:
        macros = pc.get("/api/mappings")
        assert pc.get("/api/profiles") is None
        assert _refusal(pc.api.put(url, json={"name": "X", "rfid_uid": "AA-BB"})) == (
            409,
            "Gizmo is offline",
        )

        pc.receive(PiTopics.STATUS, StatusPayload(status=DeviceStatus.ONLINE))
        assert _refusal(pc.api.delete(url)) == (409, "Gizmo did not answer, try again")
        assert pc.get("/api/mappings") == macros
    pc.close()
