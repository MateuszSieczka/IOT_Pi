from sqlalchemy.orm import Session

from pc_daemon.models import GLOBAL_APP_PROCESS, ConfigSnapshot
from pc_daemon.storage.repositories import apps, automations, mappings


def load_snapshot(session: Session) -> ConfigSnapshot:
    """Read the whole configuration as a detached, immutable ConfigSnapshot."""
    apps_by_process = {app.process_name: app for app in apps.list_all(session)}
    if GLOBAL_APP_PROCESS not in apps_by_process:
        raise RuntimeError("Database missing global '*' app entry")

    return ConfigSnapshot(
        apps_by_process=apps_by_process,
        mappings={(m.profile_id, m.app_id, m.slot): m for m in mappings.list_all(session)},
        automations=automations.list_all(session),
    )
