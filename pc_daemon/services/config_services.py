from collections.abc import Callable
from dataclasses import dataclass
from typing import Self

from pc_daemon.profiles import RemoteProfiles
from pc_daemon.services.apps import AppService
from pc_daemon.services.automations import AutomationService
from pc_daemon.services.config_store import ConfigStore
from pc_daemon.services.mappings import MappingService
from pc_daemon.services.profiles import ProfileService
from pc_daemon.storage import Database


@dataclass(frozen=True, slots=True)
class ConfigServices:
    """All services editing the configuration, sharing one change callback."""

    profiles: ProfileService
    apps: AppService
    mappings: MappingService
    automations: AutomationService

    @classmethod
    def create(
        cls, database: Database, remote_profiles: RemoteProfiles, on_changed: Callable[[], None]
    ) -> Self:
        store = ConfigStore(database, on_changed)
        return cls(
            profiles=ProfileService(store, remote_profiles),
            apps=AppService(store),
            mappings=MappingService(store),
            automations=AutomationService(store),
        )
