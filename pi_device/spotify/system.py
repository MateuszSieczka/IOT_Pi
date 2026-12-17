import logging
from collections.abc import Callable
from functools import partial
from typing import Any

import httpx

from pi_device.climate import Climate
from pi_device.config import PiConfig
from pi_device.settings import SettingsFile
from pi_device.spotify.account import SpotifyAccount, SpotifyAccountError
from pi_device.spotify.credentials import FileCredentialStore
from pi_device.spotify.http_client import create_http
from pi_device.spotify.mock_account import MockSpotifyAccount
from pi_device.spotify.mock_client import MockSpotifyClient, SpotifyMockScenario
from pi_device.spotify.models import SpotifyCommand, SpotifyUpdate
from pi_device.spotify.oauth_account import OAuthSpotifyAccount
from pi_device.spotify.pc_link import SpotifyPcLink
from pi_device.spotify.player import SpotifyPlayer
from pi_device.spotify.worker import Worker
from pi_device.storage import PiDatabase
from shared.mqtt_client import MqttPublisher, MqttRoute
from shared.mqtt_topics import PcTopics, PiOwner
from shared.protocol import FeedbackPayload
from shared.spotify_protocol import (
    SpotifyAccountCommand,
    SpotifyConnectCmd,
    SpotifyDisconnectCmd,
    SpotifyFinishLoginCmd,
    SpotifyLoginResultPayload,
    SpotifyRemoveAccountCmd,
    SpotifySetClientIdCmd,
)

logger = logging.getLogger(__name__)


class SpotifySystem:
    """Spotify on Gizmo: the player and the account, sharing one worker thread.

    Its methods only hand work over to that thread, so any thread may call them.
    """

    def __init__(
        self,
        player: SpotifyPlayer,
        account: SpotifyAccount,
        pc: SpotifyPcLink,
        http: httpx.Client | None = None,
    ) -> None:
        self._player = player
        self._account = account
        self._pc = pc
        self._http = http
        self._worker = Worker("gizmo-spotify", on_tick=player.tick)

    def routes(self) -> tuple[MqttRoute[Any], ...]:
        """Return what the PC may ask for."""
        return (MqttRoute(PcTopics.SPOTIFY_ACCOUNT_CMD, self._receive_account_command),)

    def start(self) -> None:
        self._worker.post(self._account.restore)
        self._worker.start()

    def stop(self) -> None:
        self._worker.stop()
        if self._http is not None:
            self._http.close()

    def execute(self, command: SpotifyCommand) -> None:
        self._worker.post(partial(self._player.execute, command))

    def set_active(self, is_active: bool) -> None:
        self._worker.post(partial(self._player.set_active, is_active))

    def set_climate(self, climate: Climate) -> None:
        self._worker.post(partial(self._player.set_climate, climate))

    def announce_account(self) -> None:
        self._worker.post(lambda: self._pc.announce_account(self._account.status()))

    def _receive_account_command(self, command: SpotifyAccountCommand) -> None:
        self._worker.post(partial(self._manage_account, command))

    def _manage_account(self, command: SpotifyAccountCommand) -> None:
        match command:
            case SpotifyFinishLoginCmd():
                error = _try(partial(self._account.finish_login, command))
                self._pc.report_login(SpotifyLoginResultPayload(state=command.state, error=error))
            case SpotifySetClientIdCmd(client_id=client_id):
                _try(partial(self._account.set_client_id, client_id))
            case SpotifyConnectCmd():
                _try(self._account.connect)
            case SpotifyDisconnectCmd():
                _try(self._account.disconnect)
            case SpotifyRemoveAccountCmd():
                _try(self._account.remove)


def _try(operation: Callable[[], None]) -> str | None:
    """Return the explanation of a refused operation, or None if it succeeded."""
    try:
        operation()
    except SpotifyAccountError as exc:
        logger.warning("Spotify account: %s", exc)
        return str(exc)
    return None


def create_spotify(
    cfg: PiConfig,
    *,
    database: PiDatabase,
    publisher: MqttPublisher[PiOwner],
    is_pc_online: Callable[[], bool],
    on_update: Callable[[SpotifyUpdate], None],
    on_feedback: Callable[[FeedbackPayload], None],
) -> SpotifySystem:
    """Assemble Spotify with the real account, or with a simulated one."""
    pc = SpotifyPcLink(publisher, is_pc_online)

    def announce_account() -> None:
        pc.announce_account(account.status())

    def request_login() -> None:
        error = _try(account.connect)
        if error is not None:
            on_feedback(FeedbackPayload(text=error, ok=False))
        elif not account.status().simulated:
            on_feedback(FeedbackPayload(text="See PC browser"))

    def create_player(launch_on_pc: Callable[[], bool]) -> SpotifyPlayer:
        return SpotifyPlayer(
            database=database,
            on_update=on_update,
            on_feedback=on_feedback,
            request_login=request_login,
            launch_on_pc=launch_on_pc,
        )

    account: SpotifyAccount
    if cfg.spotify_mock is not None:
        client = MockSpotifyClient.for_scenario(cfg.spotify_mock)
        player = create_player(lambda: is_pc_online() and client.launch_on_pc())
        account = MockSpotifyAccount(
            client,
            is_linked=cfg.spotify_mock != SpotifyMockScenario.UNLINKED,
            is_pc_online=is_pc_online,
            database=database,
            set_client=player.set_client,
            on_change=announce_account,
        )
        return SpotifySystem(player, account, pc)

    http = create_http()
    player = create_player(pc.launch_spotify)
    settings = SettingsFile(cfg.settings_path)

    def save_client_id(client_id: str | None) -> None:
        update = {"spotify_client_id": client_id}
        settings.save(settings.load().model_copy(update=update))

    account = OAuthSpotifyAccount(
        client_id=settings.load().spotify_client_id,
        http=http,
        store=FileCredentialStore(cfg.spotify_login_path),
        database=database,
        save_client_id=save_client_id,
        set_client=player.set_client,
        open_login_page=pc.open_login_page,
        on_change=announce_account,
    )
    return SpotifySystem(player, account, pc, http)
