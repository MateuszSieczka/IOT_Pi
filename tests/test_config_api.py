"""Rules of the configuration as the web UI sees them: answers of the API and what is stored."""

from typing import Any, Final

import pytest
from fake_pc import Pc
from httpx import Response
from sqlalchemy.exc import IntegrityError

from pc_daemon.models import ProfileData
from pc_daemon.services import ConfigServices
from pc_daemon.services.config_store import ConfigStore
from pc_daemon.storage.repositories import profiles

MUTE_STEP: Final[dict[str, Any]] = {
    "plugin": "audio",
    "action": "toggle_mute",
    "params": {"target": {"kind": "master"}},
}
SLEEP_STEP: Final[dict[str, Any]] = {"plugin": "delay", "action": "sleep", "params": {"ms": 50}}
MISSING_ID: Final[int] = 9999


def _assert_error(response: Response, status: int, detail: str) -> None:
    assert (response.status_code, response.json()) == (status, {"detail": detail})


def _profile(name: str, uid: str | None = None, *, default: bool = False) -> dict[str, Any]:
    return {"name": name, "rfid_uid": uid, "is_default": default}


def _default_ids(pc: Pc) -> list[int]:
    return [p["id"] for p in pc.get("/api/profiles") if p["is_default"]]


def test_exactly_one_profile_stays_default(pc: Pc) -> None:
    old_default = _default_ids(pc)[0]

    created = pc.api.post("/api/profiles", json=_profile("New", "UID-NEW", default=True))
    assert created.status_code == 201
    new_id = created.json()["id"]
    assert created.json() == {"id": new_id, **_profile("New", "UID-NEW", default=True)}
    assert _default_ids(pc) == [new_id]

    updated = pc.api.put(
        f"/api/profiles/{old_default}", json=_profile("Old", "UID-OLD", default=True)
    )
    assert updated.json() == {"id": old_default, **_profile("Old", "UID-OLD", default=True)}
    assert _default_ids(pc) == [old_default]
    assert pc.take_config_changes() == 2

    _assert_error(
        pc.api.put(f"/api/profiles/{old_default}", json=_profile("Old")),
        400,
        "Cannot unset default profile; mark another profile as default instead",
    )
    assert pc.take_config_changes() == 0


def test_deleting_default_profile_promotes_another_and_last_one_is_protected(pc: Pc) -> None:
    pc.api.post("/api/profiles", json=_profile("Third"))
    pc.take_config_changes()
    ids = [p["id"] for p in pc.get("/api/profiles")]
    default_id = _default_ids(pc)[0]
    remaining = [i for i in ids if i != default_id]

    assert pc.api.delete(f"/api/profiles/{default_id}").status_code == 204
    assert _default_ids(pc) == [min(remaining)]

    for profile_id in remaining[1:]:
        assert pc.api.delete(f"/api/profiles/{profile_id}").status_code == 204
    assert pc.take_config_changes() == len(ids) - 1

    _assert_error(
        pc.api.delete(f"/api/profiles/{remaining[0]}"), 400, "Cannot delete the last profile"
    )
    assert [p["id"] for p in pc.get("/api/profiles")] == remaining[:1]
    assert pc.take_config_changes() == 0


def test_rejected_profile_write_changes_nothing(pc: Pc) -> None:
    before = pc.get("/api/profiles")
    taken_uid = next(p["rfid_uid"] for p in before if p["rfid_uid"])
    other_id = next(p["id"] for p in before if p["rfid_uid"] != taken_uid)

    # The default flag moves before the UID conflict is detected, so both must be rolled back
    duplicate = _profile("Dup", taken_uid, default=True)
    _assert_error(
        pc.api.post("/api/profiles", json=duplicate), 409, "RFID UID already assigned"
    )
    _assert_error(
        pc.api.put(f"/api/profiles/{other_id}", json=duplicate),
        409,
        "RFID UID already assigned",
    )
    assert pc.get("/api/profiles") == before
    assert pc.take_config_changes() == 0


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
    profile_id = _default_ids(pc)[0]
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
    assert pc.get(f"/api/mappings?app_id={app_id}&profile_id={MISSING_ID}") == []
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


def test_automation_crud_and_conflicts(pc: Pc) -> None:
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

    orphan = {**body, "profile_id": MISSING_ID}
    _assert_error(pc.api.post("/api/automations", json=orphan), 409, "Invalid profile_id")
    _assert_error(
        pc.api.put(f"/api/automations/{automation_id}", json=orphan), 409, "Invalid profile_id"
    )
    assert pc.take_config_changes() == 0

    assert pc.api.delete(f"/api/automations/{automation_id}").status_code == 204
    assert pc.take_config_changes() == 1


def test_missing_entities_return_404_and_change_nothing(pc: Pc) -> None:
    mapping = {"profile_id": 1, "app_id": 1, "slot": "green:short", "steps": [MUTE_STEP]}
    automation = {"trigger": "profile:enter", "steps": [MUTE_STEP]}
    app = {"process_name": "x.exe", "display_name": "X"}
    cases: list[tuple[str, dict[str, Any], str]] = [
        ("profiles", _profile("X"), "Profile not found"),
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
        profiles.add(session, ProfileData(name="A", rfid_uid="SAME", is_default=False))
        profiles.add(session, ProfileData(name="B", rfid_uid="SAME", is_default=False))


def test_change_is_stored_before_it_is_announced(pc: Pc) -> None:
    seen: list[str] = []

    def read_stored_names() -> None:
        seen.extend(profile.name for profile in services.profiles.list_all())

    services = ConfigServices.create(pc.database, on_changed=read_stored_names)
    services.profiles.create(ProfileData(name="Gaming", rfid_uid=None, is_default=False))
    assert "Gaming" in seen
