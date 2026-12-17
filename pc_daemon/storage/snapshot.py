from sqlalchemy.orm import Session

from pc_daemon.models import GLOBAL_APP_PROCESS, ConfigSnapshot
from pc_daemon.storage.repositories import apps, automations, mappings, profiles


def load_snapshot(session: Session) -> ConfigSnapshot:
    """Read the whole configuration as a detached, immutable ConfigSnapshot."""
    all_profiles = profiles.list_all(session)
    if not all_profiles:
        raise RuntimeError("Database contains no profiles")

    apps_by_process = {app.process_name: app for app in apps.list_all(session)}
    if GLOBAL_APP_PROCESS not in apps_by_process:
        raise RuntimeError("Database missing global '*' app entry")

    return ConfigSnapshot(
        profiles_by_id={p.id: p for p in all_profiles},
        profiles_by_uid={p.rfid_uid: p for p in all_profiles if p.rfid_uid},
        default_profile=next((p for p in all_profiles if p.is_default), all_profiles[0]),
        apps_by_process=apps_by_process,
        mappings={(m.profile_id, m.app_id, m.slot): m for m in mappings.list_all(session)},
        automations=automations.list_all(session),
    )
