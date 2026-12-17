from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from sqlalchemy.exc import IntegrityError

from pc_daemon.models import Profile, ProfileData
from pc_daemon.services import (
    ConfigConflictError,
    ConfigNotFoundError,
    ConfigRuleError,
    ConfigServices,
)
from pc_daemon.services.config_store import ConfigStore
from pc_daemon.storage import Database
from pc_daemon.storage.repositories import profiles


class ChangeCounter:
    def __init__(self) -> None:
        self.count = 0

    def __call__(self) -> None:
        self.count += 1


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database(f"sqlite:///{(tmp_path / 'config.db').as_posix()}")
    database.initialize()
    yield database
    database.close()


@pytest.fixture
def changes() -> ChangeCounter:
    return ChangeCounter()


@pytest.fixture
def config(db: Database, changes: ChangeCounter) -> ConfigServices:
    return ConfigServices.create(db, on_changed=changes)


def _default(config: ConfigServices) -> Profile:
    (profile,) = (p for p in config.profiles.list_all() if p.is_default)
    return profile


def test_editing_default_profile_keeps_it_default(
    config: ConfigServices, changes: ChangeCounter
) -> None:
    profile = _default(config)
    renamed = config.profiles.update(
        profile.id, ProfileData(name="Desk", rfid_uid=profile.rfid_uid, is_default=True)
    )
    assert renamed == replace(profile, name="Desk")
    assert _default(config) == renamed
    assert changes.count == 1


def test_refused_changes_are_rolled_back_and_not_announced(
    config: ConfigServices, changes: ChangeCounter
) -> None:
    before = config.profiles.list_all()
    default = _default(config)

    with pytest.raises(ConfigConflictError):
        config.profiles.create(ProfileData(name="Dup", rfid_uid=default.rfid_uid, is_default=True))
    with pytest.raises(ConfigRuleError):
        config.profiles.update(
            default.id, ProfileData(name="Desk", rfid_uid=None, is_default=False)
        )
    with pytest.raises(ConfigNotFoundError):
        config.profiles.delete(9999)

    assert config.profiles.list_all() == before
    assert changes.count == 0


def test_unexpected_constraint_error_is_not_disguised_as_conflict(
    db: Database, changes: ChangeCounter
) -> None:
    store = ConfigStore(db, on_changed=changes)
    with pytest.raises(IntegrityError), store.write() as session:
        profiles.add(session, ProfileData(name="A", rfid_uid="SAME", is_default=False))
        profiles.add(session, ProfileData(name="B", rfid_uid="SAME", is_default=False))
    assert changes.count == 0


def test_change_is_stored_before_it_is_announced(db: Database) -> None:
    seen: list[set[str]] = []

    def remember_stored_names() -> None:
        seen.append({p.name for p in services.profiles.list_all()})

    services = ConfigServices.create(db, on_changed=remember_stored_names)
    services.profiles.create(ProfileData(name="Gaming", rfid_uid=None, is_default=False))
    assert "Gaming" in seen[0]
