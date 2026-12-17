from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Final
from uuid import uuid4

import httpx
import pytest
from fake_spotify import FakeSpotify, MemoryCredentialStore

from pc_daemon.spotify import SpotifyClient, SpotifyClientError
from pc_daemon.spotify.account import SpotifyAccountError, SpotifyAccountState
from pc_daemon.spotify.credentials import SpotifyCredentials
from pc_daemon.spotify.oauth import LOGIN_LIFETIME, LoginAttempt
from pc_daemon.spotify.oauth_account import LOGIN_TIMEOUT_S, OAuthSpotifyAccount
from pc_daemon.spotify.windows_credentials import WindowsCredentialStore
from pc_daemon.storage import Database, list_spotify_play_history, record_spotify_play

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
        database: Database,
        *,
        client_id: str | None = "app1",
        stored: SpotifyCredentials | None = None,
    ) -> None:
        self.now = 0.0
        self.spotify = FakeSpotify()
        self.store = MemoryCredentialStore(stored)
        self.saved_client_ids: list[str | None] = []
        self.client: SpotifyClient | None = None
        self.opened: list[str] = []
        self.changes = 0
        self.account = OAuthSpotifyAccount(
            client_id=client_id,
            redirect_uri=REDIRECT_URI,
            http=self.spotify.http,
            store=self.store,
            database=database,
            save_client_id=self.saved_client_ids.append,
            set_client=self._set_client,
            on_change=self._count_change,
            open_browser=self.opened.append,
            clock=lambda: self.now,
        )

    def _set_client(self, client: SpotifyClient | None) -> None:
        self.client = client

    def _count_change(self) -> None:
        self.changes += 1

    def state(self) -> SpotifyAccountState:
        return self.account.get_status().state

    def log_in(self) -> None:
        self.account.connect()
        redirect = self.spotify.approve_login(self.opened[-1])
        self.account.complete_login(state=redirect["state"], code=redirect["code"], error=None)


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = Database(f"sqlite:///{(tmp_path / 'account.db').as_posix()}")
    database.initialize()
    yield database
    database.close()


def test_authorize_url_contains_only_public_login_data() -> None:
    attempt = LoginAttempt("app1", REDIRECT_URI)
    query = httpx.URL(attempt.authorize_url).params
    assert query["client_id"] == "app1"
    assert query["redirect_uri"] == REDIRECT_URI
    assert query["code_challenge_method"] == "S256"
    assert attempt.verifier not in attempt.authorize_url
    assert 43 <= len(attempt.verifier) <= 128
    assert attempt.verifier not in repr(attempt)
    assert LoginAttempt("app1", REDIRECT_URI).state != attempt.state


def test_login_connects_account_and_survives_restart(db: Database) -> None:
    harness = AccountHarness(db)
    assert harness.state() == SpotifyAccountState.DISCONNECTED
    harness.log_in()

    status = harness.account.get_status()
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


def test_login_link_works_once_and_only_for_its_own_attempt(db: Database) -> None:
    harness = AccountHarness(db)
    harness.account.connect()
    redirect = harness.spotify.approve_login(harness.opened[-1])

    def finish(state: str) -> None:
        harness.account.complete_login(state=state, code=redirect["code"], error=None)

    with pytest.raises(SpotifyAccountError, match="no longer valid"):
        finish("somebody-elses-state")
    finish(redirect["state"])
    with pytest.raises(SpotifyAccountError, match="no longer valid"):
        finish(redirect["state"])

    harness.account.connect()
    late = harness.spotify.approve_login(harness.opened[-1])
    harness.now += LOGIN_TIMEOUT_S
    with pytest.raises(SpotifyAccountError, match="no longer valid"):
        finish(late["state"])


def test_refused_logins_are_explained(db: Database) -> None:
    harness = AccountHarness(db)
    harness.account.connect()
    state = harness.spotify.approve_login(harness.opened[-1])["state"]
    with pytest.raises(SpotifyAccountError, match="Access was not granted"):
        harness.account.complete_login(state=state, code=None, error="access_denied")

    harness.spotify.answer("GET", "/me", {"error": {"message": "not registered"}}, status=403)
    with pytest.raises(SpotifyAccountError, match="User Management"):
        harness.log_in()
    assert harness.state() == SpotifyAccountState.DISCONNECTED
    assert harness.store.credentials is None


def test_connecting_needs_client_id(db: Database) -> None:
    harness = AccountHarness(db, client_id=None)
    assert harness.state() == SpotifyAccountState.NOT_CONFIGURED
    with pytest.raises(SpotifyAccountError, match="Client ID"):
        harness.account.connect()

    harness.account.set_client_id("app2")
    assert harness.saved_client_ids == ["app2"]
    harness.account.connect()
    assert httpx.URL(harness.opened[-1]).params["client_id"] == "app2"


def test_changing_client_id_drops_login_made_with_the_old_one(db: Database) -> None:
    harness = AccountHarness(db, stored=STORED)
    harness.account.set_client_id("app1")
    assert harness.state() == SpotifyAccountState.CONNECTED

    harness.account.set_client_id("app2")
    assert harness.state() == SpotifyAccountState.DISCONNECTED
    assert (harness.store.credentials, harness.client) == (None, None)
    assert AccountHarness(db, client_id="app2", stored=STORED).client is None


@pytest.mark.parametrize(
    ("leave", "plays_left"),
    [
        (OAuthSpotifyAccount.disconnect, {"acc-1", "somebody"}),
        (OAuthSpotifyAccount.remove, {"somebody"}),
    ],
)
def test_disconnect_keeps_learned_plays_and_remove_deletes_them(
    db: Database, leave: Callable[[OAuthSpotifyAccount], None], plays_left: set[str]
) -> None:
    with db.transaction() as session:
        for user_id in ("acc-1", "somebody"):
            record_spotify_play(
                session,
                spotify_user_id=user_id,
                playlist_uri="spotify:playlist:x",
                playlist_name="X",
                temperature_c=20.0,
                pressure_hpa=1000.0,
                humidity_pct=50.0,
            )
    harness = AccountHarness(db, stored=STORED)
    old_client = harness.client
    assert old_client is not None
    leave(harness.account)

    assert harness.state() == SpotifyAccountState.DISCONNECTED
    assert (harness.store.credentials, harness.client) == (None, None)
    assert harness.changes == 1
    with db.session() as session:
        assert {p.spotify_user_id for p in list_spotify_play_history(session)} == plays_left

    # A request still in progress must not bring the login back
    assert old_client.is_authenticated() is False
    with pytest.raises(SpotifyClientError, match="disconnected"):
        old_client.get_devices()


def test_expired_login_asks_user_to_connect_again(db: Database) -> None:
    harness = AccountHarness(db, stored=STORED)
    harness.spotify.refresh_token = "revoked"
    client = harness.client
    assert client is not None
    with pytest.raises(SpotifyClientError, match="expired"):
        client.get_devices()
    assert harness.state() == SpotifyAccountState.LOGIN_EXPIRED
    assert harness.store.credentials is None
    assert client.is_authenticated() is False

    harness.log_in()
    assert harness.state() == SpotifyAccountState.CONNECTED


def test_windows_credential_store_roundtrip() -> None:
    store = WindowsCredentialStore(target_name=f"Gizmo/test-{uuid4()}")
    assert store.load() is None
    try:
        store.save(STORED)
        assert store.load() == STORED
    finally:
        store.delete()
    assert store.load() is None
    store.delete()
