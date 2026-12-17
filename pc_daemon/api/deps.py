from collections.abc import Callable
from dataclasses import dataclass

from pc_daemon.api.ws_hub import WsHub
from pc_daemon.engine import DaemonEngine
from pc_daemon.services import ConfigServices
from pc_daemon.spotify.account import RemoteSpotifyAccount


@dataclass(frozen=True, slots=True)
class ApiDeps:
    config: ConfigServices
    engine: DaemonEngine
    spotify: RemoteSpotifyAccount
    ws_hub: WsHub
    get_broker: Callable[[], tuple[str, int]]
    set_broker: Callable[[str, int], None]
    on_show_window: Callable[[], None] | None = None
