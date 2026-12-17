from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final

import pytest
from fake_spotify import LOGIN_CODE, FakeSpotify, MemoryCredentialStore

from pi_device.spotify.account import SpotifyAccountError
from pi_device.spotify.client import SpotifyClient, SpotifyClientError
from pi_device.spotify.credentials import SpotifyCredentials
from pi_device.spotify.oauth import LOGIN_LIFETIME, LoginAttempt
from pi_device.spotify.oauth_account import LOGIN_TIMEOUT_S, OAuthSpotifyAccount
from pi_device.storage import PiDatabase, list_spotify_plays, record_spotify_play
from shared.protocol import EnvironmentPayload
from shared.spotify_protocol import (
    SpotifyAccountState,
    SpotifyFinishLoginCmd,
    SpotifyLoginPagePayload,
)

REDIRECT_URI: Final[str] = "http://127.0.0.1:8765/api/spotify/callback"
STORED: Final[SpotifyCredentials] = SpotifyCredentials(
    client_id="app1",
    refresh_token="refresh-0",
    authorized_at=datetime(2026, 12, 1, tzinfo=UTC),
    user_id="acc-1",
    display_name="Żaneta",
)


class AccountHarness:
    def __init__(
        self,
        database: PiDatabase,
        *,
        client_id: str | None = "app1",
        stored: SpotifyCredentials | None = None,
    ) -> None:
        self.now = 0.0
        self.spotify = FakeSpotify()
        self.store = MemoryCredentialStore(stored)
        self.saved_client_ids: list[str | None] = []
        self.client: SpotifyClient | None = None
        self.pages: list[SpotifyLoginPagePayload] = []
        self.has_pc = True
        self.changes = 0
        self.account = OAuthSpotifyAccount(
            client_id=client_id,
            http=self.spotify.http,
            store=self.store,
            database=database,
            save_client_id=self.saved_client_ids.append,
            set_client=self._set_client,
            open_login_page=self._open_page,
            on_change=self._count_change,
            clock=lambda: self.now,
        )
        self.account.restore()

    def _set_client(self, client: SpotifyClient | None) -> None:
        self.client = client

    def _open_page(self, page: SpotifyLoginPagePayload) -> bool:
        self.pages.append(page)
        self.spotify.challenge = page.code_challenge
        self.spotify.redirect_uri = REDIRECT_URI
        return self.has_pc

    def _count_change(self) -> None:
        self.changes += 1

    def state(self) -> SpotifyAccountState:
        return self.account.status().state

    def finish(
        self, state: str, *, code: str | None = LOGIN_CODE, error: str | None = None
    ) -> None:
        answer = SpotifyFinishLoginCmd(
            state=state, redirect_uri=REDIRECT_URI, code=code, error=error
        )
        self.account.finish_login(answer)

    def log_in(self) -> None:
        self.account.connect()
        self.finish(self.pages[-1].state)


@pytest.fixture
def db(tmp_path: Path) -> Iterator[PiDatabase]:
    database = PiDatabase(tmp_path / "gizmo.db")
    database.migrate()
    yield database
    database.close()


def test_only_public_login_data_leaves_gizmo() -> None:
    attempt = LoginAttempt("app1")
    assert attempt.verifier not in attempt.page().model_dump_json()
    assert 43 <= len(attempt.verifier) <= 128
    assert attempt.verifier not in repr(attempt)
    assert LoginAttempt("app1").state != attempt.state


def test_login_connects_account_and_survives_restart(db: PiDatabase) -> None:
    harness = AccountHarness(db)
    assert harness.state() == SpotifyAccountState.DISCONNECTED
    harness.log_in()

    status = harness.account.status()
    assert (status.state, status.display_name) == (SpotifyAccountState.CONNECTED, "Ola")
    assert status.login_valid_until is not None
    remaining = status.login_valid_until - datetime.now(UTC)
    assert LOGIN_LIFETIME - timedelta(minutes=1) < remaining <= LOGIN_LIFETIME
    assert harness.client is not None and harness.client.get_user().id == "acc-1"

    stored = harness.store.credentials
    assert stored is not None and stored.refresh_token == "refresh-1"
    assert "refresh-1" not in repr(stored)
    restarted = AccountHarness(db, stored=stored)
    assert restarted.state() == SpotifyAccountState.CONNECTED
    assert restarted.client is not None


def test_login_works_once_and_only_for_its_own_attempt(db: PiDatabase) -> None:
    harness = AccountHarness(db)
    harness.account.connect()
    state = harness.pages[-1].state
    with pytest.raises(SpotifyAccountError, match="no longer valid"):
        harness.finish("somebody-elses-state")
    harness.finish(state)
    with pytest.raises(SpotifyAccountError, match="no longer valid"):
        harness.finish(state)

    harness.account.connect()
    harness.now += LOGIN_TIMEOUT_S
    with pytest.raises(SpotifyAccountError, match="no longer valid"):
        harness.finish(harness.pages[-1].state)


def test_refused_logins_are_explained(db: PiDatabase) -> None:
    harness = AccountHarness(db)
    harness.account.connect()
    with pytest.raises(SpotifyAccountError, match="Access was not granted"):
        harness.finish(harness.pages[-1].state, code=None, error="access_denied")

    harness.spotify.answer("GET", "/me", {"error": {"message": "not registered"}}, status=403)
    with pytest.raises(SpotifyAccountError, match="User Management"):
        harness.log_in()
    assert harness.state() == SpotifyAccountState.DISCONNECTED
    assert harness.store.credentials is None


def test_connecting_needs_client_id_and_pc(db: PiDatabase) -> None:
    harness = AccountHarness(db, client_id=None)
    assert harness.state() == SpotifyAccountState.NOT_CONFIGURED
    with pytest.raises(SpotifyAccountError, match="Set up on PC"):
        harness.account.connect()

    harness.account.set_client_id("app2")
    assert harness.saved_client_ids == ["app2"]
    harness.account.connect()
    assert harness.pages[-1].client_id == "app2"

    harness.has_pc = False
    with pytest.raises(SpotifyAccountError, match="PC offline"):
        harness.account.connect()


def test_changing_client_id_drops_login_made_with_the_old_one(db: PiDatabase) -> None:
    harness = AccountHarness(db, stored=STORED)
    harness.account.set_client_id("app1")
    assert harness.state() == SpotifyAccountState.CONNECTED

    harness.account.set_client_id("app2")
    assert harness.state() == SpotifyAccountState.DISCONNECTED
    assert (harness.store.credentials, harness.client) == (None, None)
    assert AccountHarness(db, client_id="app2", stored=STORED).client is None


@pytest.mark.parametrize(
    ("leave", "plays_left"),
    [(OAuthSpotifyAccount.disconnect, 1), (OAuthSpotifyAccount.remove, 0)],
)
def test_disconnect_keeps_learned_plays_and_remove_deletes_them(
    db: PiDatabase, leave: Callable[[OAuthSpotifyAccount], None], plays_left: int
) -> None:
    with db.transaction() as session:
        for user_id in ("acc-1", "somebody"):
            record_spotify_play(
                session,
                user_id=user_id,
                playlist_uri="spotify:playlist:x",
                playlist_name="X",
                environment=EnvironmentPayload(
                    temperature_c=20.0, pressure_hpa=1000.0, humidity_pct=50.0
                ),
            )
    harness = AccountHarness(db, stored=STORED)
    old_client = harness.client
    assert old_client is not None
    leave(harness.account)

    assert harness.state() == SpotifyAccountState.DISCONNECTED
    assert (harness.store.credentials, harness.client) == (None, None)
    assert harness.changes == 1
    with db.session() as session:
        assert len(list_spotify_plays(session, user_id="acc-1")) == plays_left
        assert len(list_spotify_plays(session, user_id="somebody")) == 1
    with pytest.raises(SpotifyClientError, match="disconnected"):
        old_client.get_devices()


def test_expired_login_asks_user_to_connect_again(db: PiDatabase) -> None:
    harness = AccountHarness(db, stored=STORED)
    harness.spotify.refresh_token = "revoked"
    assert harness.client is not None
    with pytest.raises(SpotifyClientError, match="expired"):
        harness.client.get_devices()
    assert harness.state() == SpotifyAccountState.LOGIN_EXPIRED
    assert (harness.store.credentials, harness.client) == (None, None)

    harness.log_in()
    assert harness.state() == SpotifyAccountState.CONNECTED
