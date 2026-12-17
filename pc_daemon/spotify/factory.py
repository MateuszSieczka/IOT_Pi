"""Assembles the Spotify part of the daemon for a real or simulated account."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final

import httpx

from pc_daemon.config import DaemonConfig, load_spotify_config, save_spotify_config
from pc_daemon.spotify.account import SpotifyAccount, SpotifyAccountError
from pc_daemon.spotify.http_client import create_http
from pc_daemon.spotify.mock_account import MockSpotifyAccount
from pc_daemon.spotify.mock_client import MockSpotifyClient
from pc_daemon.spotify.oauth_account import OAuthSpotifyAccount
from pc_daemon.spotify.service import SpotifyService
from pc_daemon.spotify.windows_credentials import WindowsCredentialStore
from pc_daemon.storage import Database
from shared.mqtt_client import MqttPublisher
from shared.mqtt_topics import PcOwner
from shared.protocol import FeedbackPayload

CALLBACK_PATH: Final[str] = "/api/spotify/callback"


@dataclass(frozen=True, slots=True)
class SpotifySystem:
    service: SpotifyService
    account: SpotifyAccount
    http: httpx.Client | None = None

    def stop(self) -> None:
        self.service.stop()
        if self.http is not None:
            self.http.close()


def create_spotify(
    cfg: DaemonConfig,
    *,
    database: Database,
    publisher: MqttPublisher[PcOwner],
    on_feedback: Callable[[FeedbackPayload], None],
    on_account_change: Callable[[], None],
    open_browser: Callable[[str], object],
) -> SpotifySystem:
    redirect_uri = f"{cfg.dashboard_url}{CALLBACK_PATH}"
    if cfg.spotify_mock is not None:
        client = MockSpotifyClient.for_scenario(cfg.spotify_mock)
        mock_account = MockSpotifyAccount(
            client, redirect_uri=redirect_uri, database=database, on_change=on_account_change
        )
        mock_service = SpotifyService(
            client=client,
            database=database,
            publisher=publisher,
            on_feedback=on_feedback,
            on_login_request=mock_account.connect,
            launch_pc_app=lambda: bool(client.spawn_pc_device()),
        )
        return SpotifySystem(mock_service, mock_account)

    http = create_http()
    service = SpotifyService(
        database=database,
        publisher=publisher,
        on_feedback=on_feedback,
        on_login_request=lambda: _login_from_pi(account, on_feedback),
    )
    account = OAuthSpotifyAccount(
        client_id=cfg.spotify_client_id,
        redirect_uri=redirect_uri,
        http=http,
        store=WindowsCredentialStore(),
        database=database,
        save_client_id=lambda client_id: _save_client_id(cfg.config_path, client_id),
        set_client=service.set_client,
        on_change=on_account_change,
        open_browser=open_browser,
    )
    return SpotifySystem(service, account, http)


def _login_from_pi(account: SpotifyAccount, on_feedback: Callable[[FeedbackPayload], None]) -> None:
    try:
        account.connect()
    except SpotifyAccountError:
        on_feedback(FeedbackPayload(text="Set up on PC", ok=False))
    else:
        on_feedback(FeedbackPayload(text="See PC browser"))


def _save_client_id(config_path: Path, client_id: str | None) -> None:
    save_spotify_config(config_path, replace(load_spotify_config(config_path), client_id=client_id))
