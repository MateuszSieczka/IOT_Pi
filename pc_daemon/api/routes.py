from collections.abc import Callable
from dataclasses import dataclass

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from pc_daemon.api.schemas import (
    AppIn,
    AppOut,
    AutomationIn,
    AutomationOut,
    BrokerSettingsDTO,
    MappingIn,
    MappingOut,
    ProfileIn,
    ProfileOut,
    StatusDTO,
    StatusWsMessage,
    VibeDTO,
)
from pc_daemon.api.ws_hub import WsHub
from pc_daemon.engine import DaemonEngine
from pc_daemon.services import ConfigServices


@dataclass(frozen=True, slots=True)
class ApiDeps:
    config: ConfigServices
    engine: DaemonEngine
    ws_hub: WsHub
    get_broker: Callable[[], tuple[str, int]]
    set_broker: Callable[[str, int], None]
    on_show_window: Callable[[], None] | None = None


def build_status_dto(deps: ApiDeps) -> StatusDTO:
    """Combine live DaemonEngine status with the active MQTT broker endpoint."""
    rt = deps.engine.get_status()
    host, port = deps.get_broker()
    vibe = VibeDTO.model_validate(rt.vibe) if rt.vibe is not None else None
    return StatusDTO(
        mqtt_connected=rt.mqtt_connected,
        pi_online=rt.pi_online,
        pi_mode=rt.pi_mode,
        broker_host=host,
        broker_port=port,
        active_profile_id=rt.active_profile_id,
        active_profile=rt.active_profile,
        active_app=rt.active_app,
        active_process=rt.active_process,
        last_rfid_uid=rt.last_rfid_uid,
        environment=rt.environment,
        vibe=vibe,
    )


def _register_status_routes(router: APIRouter, deps: ApiDeps) -> None:
    @router.get("/status", response_model=StatusDTO)
    def get_status() -> StatusDTO:
        return build_status_dto(deps)

    @router.put("/settings/broker", response_model=BrokerSettingsDTO)
    def update_broker(body: BrokerSettingsDTO) -> BrokerSettingsDTO:
        deps.set_broker(body.host, body.port)
        deps.ws_hub.publish_threadsafe(StatusWsMessage(data=build_status_dto(deps)))
        return BrokerSettingsDTO(host=body.host, port=body.port)

    @router.post("/window/show", include_in_schema=False)
    def show_window() -> dict[str, bool]:
        if deps.on_show_window is None:
            return {"shown": False}
        deps.on_show_window()
        return {"shown": True}

    @router.websocket("/ws")
    async def websocket_endpoint(ws: WebSocket) -> None:
        await deps.ws_hub.connect(ws)
        try:
            initial = StatusWsMessage(data=build_status_dto(deps))
            await ws.send_json(initial.model_dump(mode="json"))
            while True:
                await ws.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            deps.ws_hub.disconnect(ws)


def _register_profile_routes(router: APIRouter, deps: ApiDeps) -> None:
    @router.get("/profiles", response_model=list[ProfileOut])
    def list_profiles() -> list[ProfileOut]:
        return [ProfileOut.model_validate(p) for p in deps.config.profiles.list_all()]

    @router.post("/profiles", response_model=ProfileOut, status_code=status.HTTP_201_CREATED)
    def create_profile(body: ProfileIn) -> ProfileOut:
        return ProfileOut.model_validate(deps.config.profiles.create(body.to_data()))

    @router.put("/profiles/{profile_id}", response_model=ProfileOut)
    def update_profile(profile_id: int, body: ProfileIn) -> ProfileOut:
        return ProfileOut.model_validate(deps.config.profiles.update(profile_id, body.to_data()))

    @router.delete("/profiles/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_profile(profile_id: int) -> None:
        deps.config.profiles.delete(profile_id)


def _register_app_routes(router: APIRouter, deps: ApiDeps) -> None:
    @router.get("/apps", response_model=list[AppOut])
    def list_apps() -> list[AppOut]:
        return [AppOut.model_validate(a) for a in deps.config.apps.list_all()]

    @router.post("/apps", response_model=AppOut, status_code=status.HTTP_201_CREATED)
    def create_app(body: AppIn) -> AppOut:
        return AppOut.model_validate(deps.config.apps.create(body.to_data()))

    @router.delete("/apps/{app_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_app(app_id: int) -> None:
        deps.config.apps.delete(app_id)


def _register_mapping_routes(router: APIRouter, deps: ApiDeps) -> None:
    @router.get("/mappings", response_model=list[MappingOut])
    def list_mappings(profile_id: int | None = None, app_id: int | None = None) -> list[MappingOut]:
        mappings = deps.config.mappings.list_all(profile_id=profile_id, app_id=app_id)
        return [MappingOut.model_validate(m) for m in mappings]

    @router.post("/mappings", response_model=MappingOut, status_code=status.HTTP_201_CREATED)
    def create_mapping(body: MappingIn) -> MappingOut:
        return MappingOut.model_validate(deps.config.mappings.create(body.to_data()))

    @router.put("/mappings/{mapping_id}", response_model=MappingOut)
    def update_mapping(mapping_id: int, body: MappingIn) -> MappingOut:
        return MappingOut.model_validate(deps.config.mappings.update(mapping_id, body.to_data()))

    @router.delete("/mappings/{mapping_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_mapping(mapping_id: int) -> None:
        deps.config.mappings.delete(mapping_id)


def _register_automation_routes(router: APIRouter, deps: ApiDeps) -> None:
    @router.get("/automations", response_model=list[AutomationOut])
    def list_automations() -> list[AutomationOut]:
        return [AutomationOut.model_validate(a) for a in deps.config.automations.list_all()]

    @router.post("/automations", response_model=AutomationOut, status_code=status.HTTP_201_CREATED)
    def create_automation(body: AutomationIn) -> AutomationOut:
        return AutomationOut.model_validate(deps.config.automations.create(body.to_data()))

    @router.put("/automations/{automation_id}", response_model=AutomationOut)
    def update_automation(automation_id: int, body: AutomationIn) -> AutomationOut:
        automation = deps.config.automations.update(automation_id, body.to_data())
        return AutomationOut.model_validate(automation)

    @router.delete("/automations/{automation_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_automation(automation_id: int) -> None:
        deps.config.automations.delete(automation_id)


def create_router(deps: ApiDeps) -> APIRouter:
    """Register all /api REST and WebSocket endpoints."""
    router = APIRouter(prefix="/api")
    _register_status_routes(router, deps)
    _register_profile_routes(router, deps)
    _register_app_routes(router, deps)
    _register_mapping_routes(router, deps)
    _register_automation_routes(router, deps)
    return router
