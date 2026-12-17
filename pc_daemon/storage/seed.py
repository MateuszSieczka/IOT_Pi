from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pc_daemon.steps import dump_action_steps
from pc_daemon.storage.orm import AppORM, AutomationORM, MappingORM
from pc_daemon.storage.seed_data import APPS, AUTOMATIONS, MAPPINGS


def seed_if_empty(session: Session) -> None:
    """Store the initial configuration on the first run."""
    if session.scalar(select(func.count(AppORM.id))):
        return

    apps = {
        app.process_name: AppORM(process_name=app.process_name, display_name=app.display_name)
        for app in APPS
    }
    session.add_all(apps.values())
    # Gives ids to the apps, which the mappings refer to.
    session.flush()

    session.add_all(
        MappingORM(
            profile_id=mapping.profile_id,
            app_id=apps[mapping.process_name].id,
            slot=mapping.slot.value,
            label=mapping.label,
            steps=dump_action_steps(mapping.steps),
        )
        for mapping in MAPPINGS
    )
    session.add_all(
        AutomationORM(
            profile_id=automation.profile_id,
            trigger=automation.trigger.value,
            enabled=True,
            steps=dump_action_steps(automation.steps),
        )
        for automation in AUTOMATIONS
    )
