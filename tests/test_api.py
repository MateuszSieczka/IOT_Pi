import json
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import cast

import pytest
from fastapi.testclient import TestClient

from pc_daemon.api import WsHub, create_app
from pc_daemon.api.deps import ApiDeps
from pc_daemon.config import (
    SpotifyConfig,
    load_broker_config,
    load_spotify_config,
    parse_args,
    save_broker_config,
    save_spotify_config,
)
from pc_daemon.dispatcher import ActionDispatcher
from pc_daemon.engine import CallbackEvent, DaemonEngine, ReloadDbEvent
from pc_daemon.models import SpotifyMockScenario
from pc_daemon.mood import MoodClassifier
from pc_daemon.plugins import PluginRegistry
from pc_daemon.services import ConfigServices
from pc_daemon.spotify import MockSpotifyClient
from pc_daemon.spotify.mock_account import MockSpotifyAccount
from pc_daemon.storage import Database
from shared.mqtt_client import MqttPublisher, MqttRouter
from shared.mqtt_topics import PayloadT, PcOwner, PiTopics, TopicSpec
from shared.protocol import EnvironmentPayload


class NullPublisher(MqttPublisher[PcOwner]):
    def publish(self, topic: TopicSpec[PcOwner, PayloadT], payload: PayloadT) -> None:
        pass


def test_api_crud_openapi_and_websocket(tmp_path: Path) -> None:
    db = Database(f"sqlite:///{(tmp_path / 'api.db').as_posix()}")
    snapshot = db.initialize()
    dispatcher = ActionDispatcher(registry=PluginRegistry())
    engine = DaemonEngine(
        snapshot=snapshot,
        reload_snapshot=db.reload_snapshot,
        dispatcher=dispatcher,
        publisher=NullPublisher(),
        mood_classifier=MoodClassifier(clock=lambda: datetime(2026, 12, 16, 10, 30)),
    )
    ws_hub = WsHub()
    broker_host = "127.0.0.1"
    broker_port = 1883

    def set_broker(host: str, port: int) -> None:
        nonlocal broker_host, broker_port
        broker_host = host
        broker_port = port

    deps = ApiDeps(
        config=ConfigServices.create(db, on_changed=lambda: engine.post(ReloadDbEvent())),
        engine=engine,
        spotify=MockSpotifyAccount(
            MockSpotifyClient(), redirect_uri="", database=db, on_change=lambda: None
        ),
        ws_hub=ws_hub,
        get_broker=lambda: (broker_host, broker_port),
        set_broker=set_broker,
    )
    app = create_app(deps, static_dir=None)

    try:
        with TestClient(app) as client:
            # OpenAPI schema is generated cleanly
            openapi = client.get("/openapi.json")
            assert openapi.status_code == 200
            assert "/api/profiles" in openapi.json()["paths"]

            # Status + Environment + Vibe + Broker update
            st = client.get("/api/status").json()
            assert st["broker_host"] == "127.0.0.1"
            assert st["active_profile"] == "Default"
            assert st["environment"] is None
            assert st["vibe"] is None

            router = MqttRouter(engine.routes())
            env = EnvironmentPayload(temperature_c=22.5, pressure_hpa=1015.2, humidity_pct=46.0)
            engine.handle_event(
                CallbackEvent(lambda: router.dispatch(PiTopics.ENVIRONMENT.name, env.model_dump_json()))
            )
            st_env = client.get("/api/status").json()
            assert st_env["environment"] == {
                "temperature_c": 22.5,
                "pressure_hpa": 1015.2,
                "humidity_pct": 46.0,
            }
            assert st_env["vibe"]["mood"] == "focus"
            assert st_env["vibe"]["pressure_trend"] == "stable"

            upd = client.put("/api/settings/broker", json={"host": "192.168.1.42", "port": 1883})
            assert upd.status_code == 200
            assert (broker_host, broker_port) == ("192.168.1.42", 1883)

            # Reject whitespace-only or TOML-unsafe broker hosts
            assert (
                client.put("/api/settings/broker", json={"host": "   ", "port": 1883}).status_code
                == 422
            )
            assert (
                client.put(
                    "/api/settings/broker", json={"host": 'bad"host', "port": 1883}
                ).status_code
                == 422
            )

            # Profiles CRUD + default protection
            profiles = client.get("/api/profiles").json()
            default_profile = next(p for p in profiles if p["is_default"])
            unset_default = client.put(
                f"/api/profiles/{default_profile['id']}",
                json={
                    "name": default_profile["name"],
                    "rfid_uid": default_profile["rfid_uid"],
                    "is_default": False,
                },
            )
            assert unset_default.status_code == 400

            assert (
                client.post(
                    "/api/profiles",
                    json={"name": "   ", "rfid_uid": None, "is_default": False},
                ).status_code
                == 422
            )

            res = client.post(
                "/api/profiles",
                json={"name": "Gaming", "rfid_uid": "AA-11-22-33", "is_default": False},
            )
            assert res.status_code == 201
            profile_id = res.json()["id"]

            dup = client.post(
                "/api/profiles",
                json={"name": "Dup", "rfid_uid": "AA-11-22-33", "is_default": False},
            )
            assert dup.status_code == 409

            # Apps CRUD + global '*' protection
            apps = client.get("/api/apps").json()
            global_app = next(a for a in apps if a["process_name"] == "*")
            assert client.delete(f"/api/apps/{global_app['id']}").status_code == 400

            app_res = client.post(
                "/api/apps",
                json={"process_name": "vlc.exe", "display_name": "VLC"},
            )
            assert app_res.status_code == 201
            app_id = app_res.json()["id"]

            # Mappings CRUD
            map_res = client.post(
                "/api/mappings",
                json={
                    "profile_id": profile_id,
                    "app_id": app_id,
                    "slot": "green:short",
                    "label": "Pause",
                    "steps": [{"plugin": "keyboard", "action": "tap", "params": {"key": "space"}}],
                },
            )
            assert map_res.status_code == 201
            mapping_id = map_res.json()["id"]
            assert client.delete(f"/api/mappings/{mapping_id}").status_code == 204

            # Automations CRUD
            auto_res = client.post(
                "/api/automations",
                json={
                    "profile_id": profile_id,
                    "trigger": "profile:enter",
                    "enabled": True,
                    "steps": [
                        {
                            "plugin": "audio",
                            "action": "set_mute",
                            "params": {
                                "target": {"kind": "process", "process": "discord.exe"},
                                "muted": True,
                            },
                        }
                    ],
                },
            )
            assert auto_res.status_code == 201
            auto_id = auto_res.json()["id"]
            assert client.delete(f"/api/automations/{auto_id}").status_code == 204

            # Media transport actions on audio plugin pass strict validation
            media_map = client.post(
                "/api/mappings",
                json={
                    "profile_id": profile_id,
                    "app_id": app_id,
                    "slot": "green:double",
                    "label": "Next",
                    "steps": [
                        {
                            "plugin": "audio",
                            "action": "next",
                            "params": {"target": {"kind": "active"}},
                        }
                    ],
                },
            )
            assert media_map.status_code == 201
            assert client.delete(f"/api/mappings/{media_map.json()['id']}").status_code == 204

            # Strict enum validation rejects unknown trigger or mismatched plugin/action
            bad_trigger = client.post(
                "/api/automations",
                json={
                    "profile_id": profile_id,
                    "trigger": "invalid:trigger",
                    "enabled": True,
                    "steps": [{"plugin": "delay", "action": "sleep", "params": {"ms": 10}}],
                },
            )
            assert bad_trigger.status_code == 422

            bad_action = client.post(
                "/api/mappings",
                json={
                    "profile_id": profile_id,
                    "app_id": app_id,
                    "slot": "green:short",
                    "label": "Bad",
                    "steps": [{"plugin": "keyboard", "action": "toggle_mute", "params": {}}],
                },
            )
            assert bad_action.status_code == 422

            bad_params = client.post(
                "/api/mappings",
                json={
                    "profile_id": profile_id,
                    "app_id": app_id,
                    "slot": "green:short",
                    "label": "BadVol",
                    "steps": [
                        {
                            "plugin": "audio",
                            "action": "set_volume",
                            "params": {"target": {"kind": "active"}, "level": 5.0},
                        }
                    ],
                },
            )
            assert bad_params.status_code == 422

            bad_key = client.post(
                "/api/mappings",
                json={
                    "profile_id": profile_id,
                    "app_id": app_id,
                    "slot": "green:short",
                    "label": "BadKey",
                    "steps": [{"plugin": "keyboard", "action": "tap", "params": {"key": "ctrll"}}],
                },
            )
            assert bad_key.status_code == 422

            bad_ctrl_char = client.post(
                "/api/mappings",
                json={
                    "profile_id": profile_id,
                    "app_id": app_id,
                    "slot": "green:short",
                    "label": "BadChar",
                    "steps": [{"plugin": "keyboard", "action": "tap", "params": {"key": "\n"}}],
                },
            )
            assert bad_ctrl_char.status_code == 422

            # Reject system-reserved slot (red:long) and physically impossible slot (encoder:short)
            bad_red_long = client.post(
                "/api/mappings",
                json={
                    "profile_id": profile_id,
                    "app_id": app_id,
                    "slot": "red:long",
                    "label": "Reserved",
                    "steps": [{"plugin": "keyboard", "action": "tap", "params": {"key": "a"}}],
                },
            )
            assert bad_red_long.status_code == 422

            bad_enc_short = client.post(
                "/api/mappings",
                json={
                    "profile_id": profile_id,
                    "app_id": app_id,
                    "slot": "encoder:short",
                    "label": "BadEnc",
                    "steps": [{"plugin": "keyboard", "action": "tap", "params": {"key": "a"}}],
                },
            )
            assert bad_enc_short.status_code == 422

            # Cleanup created app and profile
            assert client.delete(f"/api/apps/{app_id}").status_code == 204
            assert client.delete(f"/api/profiles/{profile_id}").status_code == 204

            # WebSocket sends initial status payload including latest telemetry & vibe
            with client.websocket_connect("/api/ws") as ws:
                msg = ws.receive_json()
                assert msg["event"] == "status"
                assert msg["data"]["broker_host"] == "192.168.1.42"
                assert msg["data"]["environment"]["temperature_c"] == 22.5
                assert msg["data"]["vibe"]["mood"] == "focus"
    finally:
        dispatcher.close()
        db.close()


def test_broker_config_roundtrip_and_escaping(tmp_path: Path) -> None:
    cfg_path = tmp_path / "gizmo.toml"
    save_broker_config(cfg_path, "192.168.1.50", 1884)
    assert load_broker_config(cfg_path) == ("192.168.1.50", 1884)

    # Saving Spotify settings preserves [broker] and vice versa
    save_spotify_config(cfg_path, SpotifyConfig(client_id="spot-client-123"))
    # Toggling one setting keeps the other
    save_spotify_config(cfg_path, replace(load_spotify_config(cfg_path), mock=True))
    assert load_spotify_config(cfg_path) == SpotifyConfig(client_id="spot-client-123", mock=True)
    assert load_broker_config(cfg_path) == ("192.168.1.50", 1884)

    save_broker_config(cfg_path, "192.168.1.99", 1883)
    assert load_broker_config(cfg_path) == ("192.168.1.99", 1883)
    assert load_spotify_config(cfg_path) == SpotifyConfig(client_id="spot-client-123", mock=True)

    parsed = parse_args(["--config", str(cfg_path)])
    assert parsed.broker_host == "192.168.1.99"
    assert parsed.spotify_client_id == "spot-client-123"
    assert parsed.spotify_mock == SpotifyMockScenario.READY

    with pytest.raises(ValueError):
        save_broker_config(cfg_path, "   ", 1883)


def test_committed_openapi_schema_matches_fastapi() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    openapi_path = repo_root / "web_ui" / "openapi.json"
    committed = json.loads(openapi_path.read_text(encoding="utf-8"))
    live = create_app(cast(ApiDeps, None), static_dir=None).openapi()
    assert committed == live, (
        "web_ui/openapi.json is out of sync with FastAPI — run: cd web_ui && npm run gen:types"
    )
