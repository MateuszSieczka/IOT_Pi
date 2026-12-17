from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from pc_daemon.api import WsHub, create_app
from pc_daemon.api.deps import ApiDeps
from pc_daemon.dispatcher import ActionDispatcher
from pc_daemon.engine import DaemonEngine
from pc_daemon.plugins import PluginRegistry
from pc_daemon.services import ConfigServices
from pc_daemon.spotify import MockSpotifyClient
from pc_daemon.spotify.mock_account import MockSpotifyAccount
from pc_daemon.storage import Database
from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import PayloadT, PcOwner, TopicSpec

MUTE_STEP: Final[dict[str, Any]] = {
    "plugin": "audio",
    "action": "toggle_mute",
    "params": {"target": {"kind": "master"}},
}
SLEEP_STEP: Final[dict[str, Any]] = {"plugin": "delay", "action": "sleep", "params": {"ms": 50}}
MISSING_ID: Final[int] = 9999


class NullPublisher(MqttPublisher[PcOwner]):
    def publish(self, topic: TopicSpec[PcOwner, PayloadT], payload: PayloadT) -> None:
        pass


class ReloadCounter:
    def __init__(self) -> None:
        self._count = 0

    def __call__(self) -> None:
        self._count += 1

    def take(self) -> int:
        """Return how many reloads were requested since the last call."""
        count, self._count = self._count, 0
        return count


@dataclass(frozen=True, slots=True)
class Api:
    client: TestClient
    reloads: ReloadCounter

    def get(self, path: str) -> list[dict[str, Any]]:
        response = self.client.get(path)
        assert response.status_code == 200
        items: list[dict[str, Any]] = response.json()
        return items

    def default_ids(self) -> list[int]:
        return [p["id"] for p in self.get("/api/profiles") if p["is_default"]]


@pytest.fixture
def api(tmp_path: Path) -> Iterator[Api]:
    db = Database(f"sqlite:///{(tmp_path / 'config_api.db').as_posix()}")
    dispatcher = ActionDispatcher(registry=PluginRegistry())
    engine = DaemonEngine(
        snapshot=db.initialize(),
        reload_snapshot=db.reload_snapshot,
        dispatcher=dispatcher,
        publisher=NullPublisher(),
    )
    reloads = ReloadCounter()
    deps = ApiDeps(
        config=ConfigServices.create(db, on_changed=reloads),
        engine=engine,
        spotify=MockSpotifyAccount(
            MockSpotifyClient(), redirect_uri="", database=db, on_change=lambda: None
        ),
        ws_hub=WsHub(),
        get_broker=lambda: ("127.0.0.1", 1883),
        set_broker=lambda _host, _port: None,
    )
    with TestClient(create_app(deps, static_dir=None)) as client:
        yield Api(client=client, reloads=reloads)
    dispatcher.close()
    db.close()


def _assert_error(response: Response, status: int, detail: str) -> None:
    assert (response.status_code, response.json()) == (status, {"detail": detail})


def _profile(name: str, uid: str | None = None, *, default: bool = False) -> dict[str, Any]:
    return {"name": name, "rfid_uid": uid, "is_default": default}


def test_exactly_one_profile_stays_default(api: Api) -> None:
    old_default = api.default_ids()[0]

    created = api.client.post("/api/profiles", json=_profile("New", "UID-NEW", default=True))
    assert created.status_code == 201
    new_id = created.json()["id"]
    assert created.json() == {"id": new_id, **_profile("New", "UID-NEW", default=True)}
    assert api.default_ids() == [new_id]

    updated = api.client.put(
        f"/api/profiles/{old_default}", json=_profile("Old", "UID-OLD", default=True)
    )
    assert updated.json() == {"id": old_default, **_profile("Old", "UID-OLD", default=True)}
    assert api.default_ids() == [old_default]
    assert api.reloads.take() == 2

    _assert_error(
        api.client.put(f"/api/profiles/{old_default}", json=_profile("Old")),
        400,
        "Cannot unset default profile; mark another profile as default instead",
    )
    assert api.reloads.take() == 0


def test_deleting_default_profile_promotes_another_and_last_one_is_protected(api: Api) -> None:
    api.client.post("/api/profiles", json=_profile("Third"))
    api.reloads.take()
    ids = [p["id"] for p in api.get("/api/profiles")]
    default_id = api.default_ids()[0]
    remaining = [i for i in ids if i != default_id]

    assert api.client.delete(f"/api/profiles/{default_id}").status_code == 204
    assert api.default_ids() == [min(remaining)]

    for profile_id in remaining[1:]:
        assert api.client.delete(f"/api/profiles/{profile_id}").status_code == 204
    assert api.reloads.take() == len(ids) - 1

    _assert_error(
        api.client.delete(f"/api/profiles/{remaining[0]}"), 400, "Cannot delete the last profile"
    )
    assert [p["id"] for p in api.get("/api/profiles")] == remaining[:1]
    assert api.reloads.take() == 0


def test_rejected_profile_write_changes_nothing(api: Api) -> None:
    before = api.get("/api/profiles")
    taken_uid = next(p["rfid_uid"] for p in before if p["rfid_uid"])
    other_id = next(p["id"] for p in before if p["rfid_uid"] != taken_uid)

    # The default flag moves before the UID conflict is detected, so both must be rolled back
    duplicate = _profile("Dup", taken_uid, default=True)
    _assert_error(
        api.client.post("/api/profiles", json=duplicate), 409, "RFID UID already assigned"
    )
    _assert_error(
        api.client.put(f"/api/profiles/{other_id}", json=duplicate),
        409,
        "RFID UID already assigned",
    )
    assert api.get("/api/profiles") == before
    assert api.reloads.take() == 0


def test_app_rules(api: Api) -> None:
    created = api.client.post(
        "/api/apps", json={"process_name": "Blender.EXE", "display_name": "Blender"}
    )
    assert created.status_code == 201
    app_id = created.json()["id"]
    expected = {"id": app_id, "process_name": "blender.exe", "display_name": "Blender"}
    assert created.json() == expected
    assert expected in api.get("/api/apps")

    _assert_error(
        api.client.post("/api/apps", json={"process_name": "blender.exe", "display_name": "B"}),
        409,
        "App process already exists",
    )
    global_id = next(a["id"] for a in api.get("/api/apps") if a["process_name"] == "*")
    _assert_error(
        api.client.delete(f"/api/apps/{global_id}"), 400, "Cannot delete global '*' app"
    )
    assert api.reloads.take() == 1

    assert api.client.delete(f"/api/apps/{app_id}").status_code == 204
    assert expected not in api.get("/api/apps")
    assert api.reloads.take() == 1


def test_mapping_crud_filters_and_conflicts(api: Api) -> None:
    app_id = api.client.post(
        "/api/apps", json={"process_name": "blender.exe", "display_name": "Blender"}
    ).json()["id"]
    profile_id = api.default_ids()[0]
    body = {
        "profile_id": profile_id,
        "app_id": app_id,
        "slot": "green:short",
        "label": "Mute",
        "steps": [MUTE_STEP, SLEEP_STEP],
    }
    api.reloads.take()

    first = api.client.post("/api/mappings", json=body)
    assert first.status_code == 201
    mapping_id = first.json()["id"]
    assert first.json() == {"id": mapping_id, **body}
    second = api.client.post("/api/mappings", json={**body, "slot": "green:long"}).json()

    changed = {**body, "label": "Wait", "steps": [SLEEP_STEP]}
    updated = api.client.put(f"/api/mappings/{mapping_id}", json=changed)
    assert updated.json() == {"id": mapping_id, **changed}
    assert api.get(f"/api/mappings?app_id={app_id}") == [updated.json(), second]
    assert api.get(f"/api/mappings?app_id={app_id}&profile_id={MISSING_ID}") == []
    assert api.reloads.take() == 3

    _assert_error(
        api.client.post("/api/mappings", json=body),
        409,
        "Mapping slot already exists or invalid FK",
    )
    _assert_error(
        api.client.post("/api/mappings", json={**body, "app_id": MISSING_ID}),
        409,
        "Mapping slot already exists or invalid FK",
    )
    _assert_error(
        api.client.put(f"/api/mappings/{second['id']}", json=body),
        409,
        "Mapping slot conflict or invalid FK",
    )
    assert api.get(f"/api/mappings?app_id={app_id}") == [updated.json(), second]
    assert api.reloads.take() == 0

    assert api.client.delete(f"/api/mappings/{mapping_id}").status_code == 204
    assert api.get(f"/api/mappings?app_id={app_id}") == [second]
    assert api.reloads.take() == 1


def test_automation_crud_and_conflicts(api: Api) -> None:
    body = {
        "profile_id": None,
        "trigger": "profile:enter",
        "enabled": True,
        "steps": [MUTE_STEP],
    }
    created = api.client.post("/api/automations", json=body)
    assert created.status_code == 201
    automation_id = created.json()["id"]
    assert created.json() == {"id": automation_id, **body}

    changed = {**body, "enabled": False, "trigger": "profile:exit", "steps": [SLEEP_STEP]}
    updated = api.client.put(f"/api/automations/{automation_id}", json=changed)
    assert updated.json() == {"id": automation_id, **changed}
    assert updated.json() in api.get("/api/automations")
    assert api.reloads.take() == 2

    orphan = {**body, "profile_id": MISSING_ID}
    _assert_error(api.client.post("/api/automations", json=orphan), 409, "Invalid profile_id")
    _assert_error(
        api.client.put(f"/api/automations/{automation_id}", json=orphan), 409, "Invalid profile_id"
    )
    assert api.reloads.take() == 0

    assert api.client.delete(f"/api/automations/{automation_id}").status_code == 204
    assert api.reloads.take() == 1


def test_missing_entities_return_404_without_reload(api: Api) -> None:
    mapping = {"profile_id": 1, "app_id": 1, "slot": "green:short", "steps": [MUTE_STEP]}
    automation = {"trigger": "profile:enter", "steps": [MUTE_STEP]}
    cases: list[tuple[str, dict[str, Any] | None, str]] = [
        ("profiles", _profile("X"), "Profile not found"),
        ("apps", None, "App not found"),
        ("mappings", mapping, "Mapping not found"),
        ("automations", automation, "Automation not found"),
    ]
    for resource, body, detail in cases:
        url = f"/api/{resource}/{MISSING_ID}"
        if body is not None:
            _assert_error(api.client.put(url, json=body), 404, detail)
        _assert_error(api.client.delete(url), 404, detail)
    assert api.reloads.take() == 0
