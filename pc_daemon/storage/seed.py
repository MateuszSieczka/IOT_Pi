from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pc_daemon.steps import dump_action_steps
from pc_daemon.storage.orm import AppORM, AutomationORM, MappingORM, ProfileORM
from pc_daemon.storage.seed_data import APPS, AUTOMATIONS, MAPPINGS, PROFILES


def seed_if_empty(session: Session) -> None:
    """Store the initial configuration on the first run."""
    if session.scalar(select(func.count(ProfileORM.id))):
        return

    profiles = {
        profile.name: ProfileORM(
            name=profile.name, rfid_uid=profile.rfid_uid, is_default=profile.is_default
        )
        for profile in PROFILES
    }
    apps = {
        app.process_name: AppORM(process_name=app.process_name, display_name=app.display_name)
        for app in APPS
    }
    session.add_all([*profiles.values(), *apps.values()])
    # Gives ids to profiles and apps, which the rest refers to.
    session.flush()

    session.add_all(
        MappingORM(
            profile_id=profiles[mapping.profile].id,
            app_id=apps[mapping.process_name].id,
            slot=mapping.slot.value,
            label=mapping.label,
            steps=dump_action_steps(mapping.steps),
        )
        for mapping in MAPPINGS
    )
    session.add_all(
        AutomationORM(
            profile_id=profiles[automation.profile].id,
            trigger=automation.trigger.value,
            enabled=True,
            steps=dump_action_steps(automation.steps),
        )
        for automation in AUTOMATIONS
    )
