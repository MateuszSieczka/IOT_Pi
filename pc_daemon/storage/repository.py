from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from pc_daemon.models import (
    GLOBAL_APP_PROCESS,
    ActionStep,
    AppConfig,
    Automation,
    ConfigSnapshot,
    Mapping,
    PluginName,
    Profile,
    TriggerType,
    parse_action,
)
from pc_daemon.storage.orm import AppORM, AutomationORM, MappingORM, ProfileORM
from shared.protocol import ControlType, GestureType


def _parse_steps(raw_steps: list[dict[str, Any]]) -> tuple[ActionStep, ...]:
    parsed: list[ActionStep] = []
    for step in raw_steps:
        plugin = PluginName(step["plugin"])
        action = parse_action(plugin, str(step["action"]))
        parsed.append(ActionStep(plugin=plugin, action=action, params=dict(step.get("params", {}))))
    return tuple(parsed)


def load_snapshot(session: Session) -> ConfigSnapshot:
    profile_rows = session.scalars(select(ProfileORM)).all()
    if not profile_rows:
        raise RuntimeError("Database contains no profiles")

    profiles_by_id: dict[int, Profile] = {}
    profiles_by_uid: dict[str, Profile] = {}
    default_profile: Profile | None = None

    for profile_row in profile_rows:
        profile = Profile(
            id=profile_row.id,
            name=profile_row.name,
            rfid_uid=profile_row.rfid_uid,
            is_default=profile_row.is_default,
        )
        profiles_by_id[profile.id] = profile
        if profile.rfid_uid:
            profiles_by_uid[profile.rfid_uid] = profile
        if profile.is_default:
            default_profile = profile

    if default_profile is None:
        default_profile = next(iter(profiles_by_id.values()))

    app_rows = session.scalars(select(AppORM)).all()
    apps_by_process = {
        app_row.process_name.lower(): AppConfig(
            id=app_row.id,
            process_name=app_row.process_name.lower(),
            display_name=app_row.display_name,
        )
        for app_row in app_rows
    }
    if GLOBAL_APP_PROCESS not in apps_by_process:
        raise RuntimeError("Database missing global '*' app entry")

    mapping_rows = session.scalars(select(MappingORM)).all()
    mappings: dict[tuple[int, int, ControlType, GestureType], Mapping] = {}
    for mapping_row in mapping_rows:
        control = ControlType(mapping_row.control)
        gesture = GestureType(mapping_row.gesture)
        mapping = Mapping(
            id=mapping_row.id,
            profile_id=mapping_row.profile_id,
            app_id=mapping_row.app_id,
            control=control,
            gesture=gesture,
            label=mapping_row.label,
            steps=_parse_steps(mapping_row.steps_json),
        )
        mappings[(mapping.profile_id, mapping.app_id, control, gesture)] = mapping

    automation_rows = session.scalars(select(AutomationORM)).all()
    automations = tuple(
        Automation(
            id=auto_row.id,
            profile_id=auto_row.profile_id,
            trigger=TriggerType(auto_row.trigger),
            enabled=auto_row.enabled,
            steps=_parse_steps(auto_row.steps_json),
        )
        for auto_row in automation_rows
    )

    return ConfigSnapshot(
        profiles_by_id=profiles_by_id,
        profiles_by_uid=profiles_by_uid,
        default_profile=default_profile,
        apps_by_process=apps_by_process,
        mappings=mappings,
        automations=automations,
    )
