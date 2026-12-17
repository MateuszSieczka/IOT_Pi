"""Deterministic ids of starter profiles, shared only by the Pi migration and PC seed."""

from typing import Final
from uuid import NAMESPACE_URL, UUID, uuid5

_SEED_NAMESPACE: Final[UUID] = uuid5(NAMESPACE_URL, "https://gizmo.local/profiles")

DEFAULT_SEED_PROFILE_ID: Final[UUID] = uuid5(_SEED_NAMESPACE, "default")
WORK_SEED_PROFILE_ID: Final[UUID] = uuid5(_SEED_NAMESPACE, "work")
