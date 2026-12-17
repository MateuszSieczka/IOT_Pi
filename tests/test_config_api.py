"""Rules of the configuration as the web UI sees them: answers of the API and what is stored."""

from typing import Any, Final

import pytest
from fake_pc import Pc
from httpx import Response
from sqlalchemy.exc import IntegrityError

from pc_daemon.models import AppData
from pc_daemon.services.apps import AppService
from pc_daemon.services.config_store import ConfigStore
from pc_daemon.storage.repositories import apps
from shared.profile_protocol import DEFAULT_PROFILE_ID, WORK_PROFILE_ID

MUTE_STEP: Final[dict[str, Any]] = {
    "plugin": "audio",
    "action": "toggle_mute",
    "params": {"target": {"kind": "master"}},
}
SLEEP_STEP: Final[dict[str, Any]] = {"plugin": "delay", "action": "sleep", "params": {"ms": 50}}
MISSING_ID: Final[int] = 9999


def _assert_error(response: Response, status: int, detail: str) -> None:
    assert (response.status_code, response.json()) == (status, {"detail": detail})


def test_app_rules(pc: Pc) -> None:
    created = pc.api.post(
        "/api/apps", json={"process_name": "Blender.EXE", "display_name": "Blender"}
    )
    assert created.status_code == 201
    app_id = created.json()["id"]
    expected = {"id": app_id, "process_name": "blender.exe", "display_name": "Blender"}
    assert created.json() == expected
    assert expected in pc.get("/api/apps")

    _assert_error(
        pc.api.post("/api/apps", json={"process_name": "blender.exe", "display_name": "B"}),
        409,
        "App process already exists",
    )
    corrected = {"process_name": "blender-5.exe", "display_name": "Blender 5"}
    updated = pc.api.put(f"/api/apps/{app_id}", json=corrected)
    assert updated.json() == {"id": app_id, **corrected}
    _assert_error(
        pc.api.put(f"/api/apps/{app_id}", json={**corrected, "process_name": "chrome.exe"}),
        409,
        "App process already exists",
    )
    assert pc.take_config_changes() == 2

    assert pc.api.delete(f"/api/apps/{app_id}").status_code == 204
    assert updated.json() not in pc.get("/api/apps")
    assert pc.take_config_changes() == 1


def test_global_app_can_only_be_renamed(pc: Pc) -> None:
    url = f"/api/apps/{next(a['id'] for a in pc.get('/api/apps') if a['process_name'] == '*')}"
    renamed = {"process_name": "*", "display_name": "Anything else"}
    assert pc.api.put(url, json=renamed).json()["display_name"] == "Anything else"
    _assert_error(
        pc.api.put(url, json={**renamed, "process_name": "code2.exe"}),
        400,
        "Cannot change the process of global '*' app",
    )
    _assert_error(pc.api.delete(url), 400, "Cannot delete global '*' app")
    assert pc.take_config_changes() == 1


def test_mapping_crud_filters_and_conflicts(pc: Pc) -> None:
    app_id = pc.api.post(
        "/api/apps", json={"process_name": "blender.exe", "display_name": "Blender"}
    ).json()["id"]
    profile_id = str(WORK_PROFILE_ID)
    body = {
        "profile_id": profile_id,
        "app_id": app_id,
        "slot": "green:short",
        "label": "Mute",
        "steps": [MUTE_STEP, SLEEP_STEP],
    }
    pc.take_config_changes()

    first = pc.api.post("/api/mappings", json=body)
    assert first.status_code == 201
    mapping_id = first.json()["id"]
    assert first.json() == {"id": mapping_id, **body}
    second = pc.api.post("/api/mappings", json={**body, "slot": "green:long"}).json()

    changed = {**body, "label": "Wait", "steps": [SLEEP_STEP]}
    updated = pc.api.put(f"/api/mappings/{mapping_id}", json=changed)
    assert updated.json() == {"id": mapping_id, **changed}
    assert pc.get(f"/api/mappings?app_id={app_id}") == [updated.json(), second]
    assert pc.get(f"/api/mappings?app_id={app_id}&profile_id={DEFAULT_PROFILE_ID}") == []
    assert pc.take_config_changes() == 3

    _assert_error(
        pc.api.post("/api/mappings", json=body),
        409,
        "Mapping slot already exists or invalid FK",
    )
    _assert_error(
        pc.api.post("/api/mappings", json={**body, "app_id": MISSING_ID}),
        409,
        "Mapping slot already exists or invalid FK",
    )
    _assert_error(
        pc.api.put(f"/api/mappings/{second['id']}", json=body),
        409,
        "Mapping slot conflict or invalid FK",
    )
    assert pc.get(f"/api/mappings?app_id={app_id}") == [updated.json(), second]
    assert pc.take_config_changes() == 0

    assert pc.api.delete(f"/api/mappings/{mapping_id}").status_code == 204
    assert pc.get(f"/api/mappings?app_id={app_id}") == [second]
    assert pc.take_config_changes() == 1


def test_automation_crud(pc: Pc) -> None:
    body = {
        "profile_id": None,
        "trigger": "profile:enter",
        "enabled": True,
        "steps": [MUTE_STEP],
    }
    created = pc.api.post("/api/automations", json=body)
    assert created.status_code == 201
    automation_id = created.json()["id"]
    assert created.json() == {"id": automation_id, **body}

    changed = {**body, "enabled": False, "trigger": "profile:exit", "steps": [SLEEP_STEP]}
    updated = pc.api.put(f"/api/automations/{automation_id}", json=changed)
    assert updated.json() == {"id": automation_id, **changed}
    assert updated.json() in pc.get("/api/automations")
    assert pc.take_config_changes() == 2

    assert pc.api.delete(f"/api/automations/{automation_id}").status_code == 204
    assert pc.take_config_changes() == 1


def test_missing_entities_return_404_and_change_nothing(pc: Pc) -> None:
    mapping = {
        "profile_id": str(WORK_PROFILE_ID),
        "app_id": 1,
        "slot": "green:short",
        "steps": [MUTE_STEP],
    }
    automation = {"trigger": "profile:enter", "steps": [MUTE_STEP]}
    app = {"process_name": "x.exe", "display_name": "X"}
    cases: list[tuple[str, dict[str, Any], str]] = [
        ("apps", app, "App not found"),
        ("mappings", mapping, "Mapping not found"),
        ("automations", automation, "Automation not found"),
    ]
    for resource, body, detail in cases:
        url = f"/api/{resource}/{MISSING_ID}"
        _assert_error(pc.api.put(url, json=body), 404, detail)
        _assert_error(pc.api.delete(url), 404, detail)
    assert pc.take_config_changes() == 0


def test_unexpected_database_error_is_not_disguised_as_a_conflict(pc: Pc) -> None:
    store = ConfigStore(pc.database, on_changed=lambda: None)
    with pytest.raises(IntegrityError), store.write() as session:
        apps.add(session, AppData(process_name="same.exe", display_name="A"))
        apps.add(session, AppData(process_name="same.exe", display_name="B"))


def test_change_is_stored_before_it_is_announced(pc: Pc) -> None:
    seen: list[str] = []

    def read_stored_names() -> None:
        seen.extend(app.display_name for app in service.list_all())

    service = AppService(ConfigStore(pc.database, on_changed=read_stored_names))
    service.create(AppData(process_name="blender.exe", display_name="Blender"))
    assert "Blender" in seen
