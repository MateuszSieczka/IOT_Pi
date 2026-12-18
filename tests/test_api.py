import json
from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import pytest
from fake_pc import EVENTS_URL, Pc
from starlette.testclient import WebSocketDenialResponse

from pc_daemon.api import create_app
from pc_daemon.api.deps import ApiDeps
from pc_daemon.config import load_broker_config, parse_args, save_broker_config
from shared.mqtt_topics import PiTopics
from shared.protocol import EnvironmentPayload, Mood, MoodPayload, PressureTrend


def test_web_ui_learns_the_status_at_once_and_on_request(pc: Pc) -> None:
    before = pc.get("/api/status")
    assert (before["active_profile"], before["environment"]) == (None, None)

    environment = EnvironmentPayload(temperature_c=22.5, pressure_hpa=1015.2, humidity_pct=46.0)
    vibe = MoodPayload(
        mood=Mood.FOCUS,
        pressure_trend=PressureTrend.STABLE,
        pressure_delta_hpa=0.5,
        reason=("workday",),
    )
    pc.receive(PiTopics.ENVIRONMENT, environment)
    pc.receive(PiTopics.MOOD, vibe)
    status = pc.get("/api/status")
    assert status["environment"] == environment.model_dump(mode="json")
    assert status["vibe"] == vibe.model_dump(mode="json")
    with pc.api.websocket_connect(EVENTS_URL) as ws:
        assert ws.receive_json() == {
            "event": "snapshot",
            "data": {"status": status, "profiles": None, "spotify_account": None},
        }


def test_broker_can_be_changed(pc: Pc) -> None:
    with pc.api.websocket_connect(EVENTS_URL) as ws:
        assert ws.receive_json()["event"] == "snapshot"
        address = {"host": "192.168.1.42", "port": 1884}
        assert pc.api.put("/api/settings/broker", json=address).json() == address
        assert pc.broker == ("192.168.1.42", 1884)
        update = ws.receive_json()
        assert update["event"] == "status"
        assert update["data"]["broker_host"] == "192.168.1.42"
        assert update["data"]["connection_state"] == "connecting"

    for host in ("   ", 'bad"host'):
        refused = pc.api.put("/api/settings/broker", json={"host": host, "port": 1883})
        assert refused.status_code == 422
    assert pc.broker == ("192.168.1.42", 1884)


def test_second_start_of_the_program_shows_the_window_of_the_first(pc: Pc) -> None:
    assert pc.api.post("/api/window/show").json() == {"shown": True}
    assert pc.windows_shown == 1


def test_pages_of_other_sites_cannot_use_the_api(pc: Pc) -> None:
    foreign = {"Origin": "https://evil.example"}
    # Without a body such a request needs no permission, so the browser would really send it
    assert pc.api.post("/api/spotify/login", headers=foreign).status_code == 403
    with pytest.raises(WebSocketDenialResponse), pc.api.websocket_connect(
        EVENTS_URL, headers=foreign
    ):
        pass
    # The name of a foreign site can be made to lead to this computer
    assert pc.api.get("/api/status", headers={"Host": "evil.example"}).status_code == 400

    for page in ("http://127.0.0.1:8765", "http://localhost:5173"):
        assert pc.api.get("/api/status", headers={"Origin": page}).status_code == 200


def _step(plugin: str, action: str, **params: Any) -> dict[str, Any]:
    return {"plugin": plugin, "action": action, "params": params}


TAP_A = _step("keyboard", "tap", key="a")


@pytest.mark.parametrize(
    ("slot", "step", "status"),
    [
        ("green:short", TAP_A, 201),
        ("green:short", _step("audio", "next", target={"kind": "active"}), 201),
        ("red:long", TAP_A, 422),  # reserved for the app menu
        ("encoder:short", TAP_A, 422),  # the encoder cannot be pressed
        ("green:short", _step("keyboard", "toggle_mute"), 422),
        ("green:short", _step("keyboard", "tap", key="ctrll"), 422),
        ("green:short", _step("keyboard", "tap", key="\n"), 422),
        (
            "green:short",
            _step("audio", "set_volume", target={"kind": "active"}, level=5.0),
            422,
        ),
    ],
)
def test_only_macros_that_can_work_are_stored(
    pc: Pc, slot: str, step: dict[str, Any], status: int
) -> None:
    app = pc.api.post("/api/apps", json={"process_name": "vlc.exe", "display_name": "VLC"}).json()
    mapping = {
        "profile_id": str(uuid4()),
        "app_id": app["id"],
        "slot": slot,
        "steps": [step],
    }
    assert pc.api.post("/api/mappings", json=mapping).status_code == status


def test_broker_address_survives_restart(tmp_path: Path) -> None:
    path = tmp_path / "gizmo.toml"
    save_broker_config(path, "192.168.1.50", 1884)
    # Sections of older versions do not get in the way
    with path.open("a", encoding="utf-8") as file:
        file.write("[spotify]\nmock = true\n")
    assert load_broker_config(path) == ("192.168.1.50", 1884)
    assert parse_args(["--config", str(path)]).broker_host == "192.168.1.50"
    assert parse_args(["--config", str(path), "--broker", "gizmo"]).broker_host == "gizmo"


def test_committed_openapi_schema_matches_fastapi() -> None:
    openapi_path = Path(__file__).resolve().parent.parent / "web_ui" / "openapi.json"
    committed = json.loads(openapi_path.read_text(encoding="utf-8"))
    live = create_app(cast(ApiDeps, None), static_dir=None).openapi()
    assert committed == live, (
        "web_ui/openapi.json is out of sync with FastAPI — run: cd web_ui && npm run gen:types"
    )
