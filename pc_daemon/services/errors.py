from enum import StrEnum
from typing import TypeVar

from pc_daemon.errors import ConflictError, NotFoundError, RuleError

_T = TypeVar("_T")


class ConfigEntity(StrEnum):
    PROFILE = "Profile"
    APP = "App"
    MAPPING = "Mapping"
    AUTOMATION = "Automation"


class ConfigConflict(StrEnum):
    """Collisions detected by database constraints, with the message shown to the user."""

    RFID_UID_TAKEN = "RFID UID already assigned"
    APP_EXISTS = "App process already exists"
    MAPPING_CREATE = "Mapping slot already exists or invalid FK"
    MAPPING_UPDATE = "Mapping slot conflict or invalid FK"
    UNKNOWN_PROFILE = "Invalid profile_id"


class ConfigNotFoundError(NotFoundError):
    """The edited entity does not exist."""

    def __init__(self, entity: ConfigEntity) -> None:
        super().__init__(f"{entity.value} not found")


class ConfigConflictError(ConflictError):
    """The change collides with other stored data."""

    def __init__(self, conflict: ConfigConflict) -> None:
        super().__init__(conflict.value)


class ConfigRuleError(RuleError):
    """The change would break a configuration rule."""


def require(value: _T | None, entity: ConfigEntity) -> _T:
    if value is None:
        raise ConfigNotFoundError(entity)
    return value
