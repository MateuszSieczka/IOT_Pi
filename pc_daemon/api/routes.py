from collections.abc import Callable
from dataclasses import dataclass

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from pc_daemon.api.schemas import (
    ActionStepDTO,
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
)
from pc_daemon.api.ws_hub import WsHub
from pc_daemon.engine import DaemonEngine, ReloadDbEvent
from pc_daemon.models import GLOBAL_APP_PROCESS, TriggerType, WsEventType
from pc_daemon.storage import Database
from pc_daemon.storage.orm import AppORM, AutomationORM, MappingORM, ProfileORM
from shared.protocol import AppMode, ControlType, GestureType


@dataclass(frozen=True, slots=True)
class ApiDeps:
    database: Database
    engine: DaemonEngine
    ws_hub: WsHub
    get_broker: Callable[[], tuple[str, int]]
    set_broker: Callable[[str, int], None]


def _to_mapping_out(row: MappingORM) -> MappingOut:
    return MappingOut(
        id=row.id,
        profile_id=row.profile_id,
        app_id=row.app_id,
        control=ControlType(row.control),
        gesture=GestureType(row.gesture),
        label=row.label,
        steps=[ActionStepDTO.model_validate(step) for step in row.steps_json],
    )


def _to_automation_out(row: AutomationORM) -> AutomationOut:
    return AutomationOut(
        id=row.id,
        profile_id=row.profile_id,
        trigger=TriggerType(row.trigger),
        enabled=row.enabled,
        steps=[ActionStepDTO.model_validate(step) for step in row.steps_json],
    )


def build_status_dto(deps: ApiDeps) -> StatusDTO:
    rt = deps.engine.get_status()
    host, port = deps.get_broker()
    return StatusDTO(
        mqtt_connected=rt.mqtt_connected,
        pi_online=rt.pi_online,
        pi_mode=AppMode(rt.pi_mode),
        broker_host=host,
        broker_port=port,
        active_profile_id=rt.active_profile_id,
        active_profile=rt.active_profile,
        active_app=rt.active_app,
        active_process=rt.active_process,
        last_rfid_uid=rt.last_rfid_uid,
    )


def _register_status_routes(router: APIRouter, deps: ApiDeps) -> None:
    @router.get("/status", response_model=StatusDTO)
    def get_status() -> StatusDTO:
        return build_status_dto(deps)

    @router.put("/settings/broker", response_model=BrokerSettingsDTO)
    def update_broker(body: BrokerSettingsDTO) -> BrokerSettingsDTO:
        host = body.host.strip()
        deps.set_broker(host, body.port)
        deps.ws_hub.publish_threadsafe(WsEventType.STATUS, build_status_dto(deps).model_dump())
        return BrokerSettingsDTO(host=host, port=body.port)

    @router.websocket("/ws")
    async def websocket_endpoint(ws: WebSocket) -> None:
        await deps.ws_hub.connect(ws)
        try:
            await ws.send_json(
                {"event": WsEventType.STATUS.value, "data": build_status_dto(deps).model_dump()}
            )
            while True:
                await ws.receive_text()
        except WebSocketDisconnect:
            deps.ws_hub.disconnect(ws)


def _register_profile_routes(router: APIRouter, deps: ApiDeps) -> None:
    @router.get("/profiles", response_model=list[ProfileOut])
    def list_profiles() -> list[ProfileOut]:
        with deps.database.session() as session:
            rows = session.scalars(select(ProfileORM).order_by(ProfileORM.id)).all()
            return [ProfileOut.model_validate(r) for r in rows]

    @router.post("/profiles", response_model=ProfileOut, status_code=status.HTTP_201_CREATED)
    def create_profile(body: ProfileIn) -> ProfileOut:
        rfid_uid = body.rfid_uid.strip() if body.rfid_uid else None
        with deps.database.session() as session:
            if body.is_default:
                session.execute(update(ProfileORM).values(is_default=False))
            row = ProfileORM(name=body.name.strip(), rfid_uid=rfid_uid, is_default=body.is_default)
            session.add(row)
            try:
                session.commit()
            except IntegrityError as exc:
                session.rollback()
                raise HTTPException(status_code=409, detail="RFID UID already assigned") from exc
            session.refresh(row)
            out = ProfileOut.model_validate(row)
        deps.engine.post(ReloadDbEvent())
        return out

    @router.put("/profiles/{profile_id}", response_model=ProfileOut)
    def update_profile(profile_id: int, body: ProfileIn) -> ProfileOut:
        rfid_uid = body.rfid_uid.strip() if body.rfid_uid else None
        with deps.database.session() as session:
            row = session.get(ProfileORM, profile_id)
            if row is None:
                raise HTTPException(status_code=404, detail="Profile not found")
            if body.is_default:
                session.execute(update(ProfileORM).values(is_default=False))
            row.name = body.name.strip()
            row.rfid_uid = rfid_uid
            row.is_default = body.is_default
            try:
                session.commit()
            except IntegrityError as exc:
                session.rollback()
                raise HTTPException(status_code=409, detail="RFID UID already assigned") from exc
            session.refresh(row)
            out = ProfileOut.model_validate(row)
        deps.engine.post(ReloadDbEvent())
        return out

    @router.delete("/profiles/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_profile(profile_id: int) -> None:
        with deps.database.session() as session:
            total = session.scalar(select(func.count(ProfileORM.id))) or 0
            if total <= 1:
                raise HTTPException(status_code=400, detail="Cannot delete the last profile")
            row = session.get(ProfileORM, profile_id)
            if row is None:
                raise HTTPException(status_code=404, detail="Profile not found")
            was_default = row.is_default
            session.delete(row)
            session.flush()
            if was_default:
                first = session.scalars(select(ProfileORM).order_by(ProfileORM.id)).first()
                if first is not None:
                    first.is_default = True
            session.commit()
        deps.engine.post(ReloadDbEvent())


def _register_app_routes(router: APIRouter, deps: ApiDeps) -> None:
    @router.get("/apps", response_model=list[AppOut])
    def list_apps() -> list[AppOut]:
        with deps.database.session() as session:
            rows = session.scalars(select(AppORM).order_by(AppORM.id)).all()
            return [AppOut.model_validate(r) for r in rows]

    @router.post("/apps", response_model=AppOut, status_code=status.HTTP_201_CREATED)
    def create_app(body: AppIn) -> AppOut:
        with deps.database.session() as session:
            row = AppORM(
                process_name=body.process_name.strip().lower(),
                display_name=body.display_name.strip(),
            )
            session.add(row)
            try:
                session.commit()
            except IntegrityError as exc:
                session.rollback()
                raise HTTPException(status_code=409, detail="App process already exists") from exc
            session.refresh(row)
            out = AppOut.model_validate(row)
        deps.engine.post(ReloadDbEvent())
        return out

    @router.delete("/apps/{app_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_app(app_id: int) -> None:
        with deps.database.session() as session:
            row = session.get(AppORM, app_id)
            if row is None:
                raise HTTPException(status_code=404, detail="App not found")
            if row.process_name == GLOBAL_APP_PROCESS:
                raise HTTPException(status_code=400, detail="Cannot delete global '*' app")
            session.delete(row)
            session.commit()
        deps.engine.post(ReloadDbEvent())


def _register_mapping_routes(router: APIRouter, deps: ApiDeps) -> None:
    @router.get("/mappings", response_model=list[MappingOut])
    def list_mappings(profile_id: int | None = None, app_id: int | None = None) -> list[MappingOut]:
        stmt = select(MappingORM).order_by(MappingORM.id)
        if profile_id is not None:
            stmt = stmt.where(MappingORM.profile_id == profile_id)
        if app_id is not None:
            stmt = stmt.where(MappingORM.app_id == app_id)
        with deps.database.session() as session:
            rows = session.scalars(stmt).all()
            return [_to_mapping_out(r) for r in rows]

    @router.post("/mappings", response_model=MappingOut, status_code=status.HTTP_201_CREATED)
    def create_mapping(body: MappingIn) -> MappingOut:
        with deps.database.session() as session:
            row = MappingORM(
                profile_id=body.profile_id,
                app_id=body.app_id,
                control=body.control.value,
                gesture=body.gesture.value,
                label=body.label.strip(),
                steps_json=[s.model_dump(mode="json") for s in body.steps],
            )
            session.add(row)
            try:
                session.commit()
            except IntegrityError as exc:
                session.rollback()
                msg = "Mapping slot already exists or invalid FK"
                raise HTTPException(status_code=409, detail=msg) from exc
            session.refresh(row)
            out = _to_mapping_out(row)
        deps.engine.post(ReloadDbEvent())
        return out

    @router.put("/mappings/{mapping_id}", response_model=MappingOut)
    def update_mapping(mapping_id: int, body: MappingIn) -> MappingOut:
        with deps.database.session() as session:
            row = session.get(MappingORM, mapping_id)
            if row is None:
                raise HTTPException(status_code=404, detail="Mapping not found")
            row.profile_id = body.profile_id
            row.app_id = body.app_id
            row.control = body.control.value
            row.gesture = body.gesture.value
            row.label = body.label.strip()
            row.steps_json = [s.model_dump(mode="json") for s in body.steps]
            try:
                session.commit()
            except IntegrityError as exc:
                session.rollback()
                msg = "Mapping slot conflict or invalid FK"
                raise HTTPException(status_code=409, detail=msg) from exc
            session.refresh(row)
            out = _to_mapping_out(row)
        deps.engine.post(ReloadDbEvent())
        return out

    @router.delete("/mappings/{mapping_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_mapping(mapping_id: int) -> None:
        with deps.database.session() as session:
            row = session.get(MappingORM, mapping_id)
            if row is None:
                raise HTTPException(status_code=404, detail="Mapping not found")
            session.delete(row)
            session.commit()
        deps.engine.post(ReloadDbEvent())


def _register_automation_routes(router: APIRouter, deps: ApiDeps) -> None:
    @router.get("/automations", response_model=list[AutomationOut])
    def list_automations() -> list[AutomationOut]:
        with deps.database.session() as session:
            rows = session.scalars(select(AutomationORM).order_by(AutomationORM.id)).all()
            return [_to_automation_out(r) for r in rows]

    @router.post("/automations", response_model=AutomationOut, status_code=status.HTTP_201_CREATED)
    def create_automation(body: AutomationIn) -> AutomationOut:
        with deps.database.session() as session:
            row = AutomationORM(
                profile_id=body.profile_id,
                trigger=body.trigger.value,
                enabled=body.enabled,
                steps_json=[s.model_dump(mode="json") for s in body.steps],
            )
            session.add(row)
            try:
                session.commit()
            except IntegrityError as exc:
                session.rollback()
                raise HTTPException(status_code=409, detail="Invalid profile_id") from exc
            session.refresh(row)
            out = _to_automation_out(row)
        deps.engine.post(ReloadDbEvent())
        return out

    @router.put("/automations/{automation_id}", response_model=AutomationOut)
    def update_automation(automation_id: int, body: AutomationIn) -> AutomationOut:
        with deps.database.session() as session:
            row = session.get(AutomationORM, automation_id)
            if row is None:
                raise HTTPException(status_code=404, detail="Automation not found")
            row.profile_id = body.profile_id
            row.trigger = body.trigger.value
            row.enabled = body.enabled
            row.steps_json = [s.model_dump(mode="json") for s in body.steps]
            try:
                session.commit()
            except IntegrityError as exc:
                session.rollback()
                raise HTTPException(status_code=409, detail="Invalid profile_id") from exc
            session.refresh(row)
            out = _to_automation_out(row)
        deps.engine.post(ReloadDbEvent())
        return out

    @router.delete("/automations/{automation_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_automation(automation_id: int) -> None:
        with deps.database.session() as session:
            row = session.get(AutomationORM, automation_id)
            if row is None:
                raise HTTPException(status_code=404, detail="Automation not found")
            session.delete(row)
            session.commit()
        deps.engine.post(ReloadDbEvent())


def create_router(deps: ApiDeps) -> APIRouter:
    router = APIRouter(prefix="/api")
    _register_status_routes(router, deps)
    _register_profile_routes(router, deps)
    _register_app_routes(router, deps)
    _register_mapping_routes(router, deps)
    _register_automation_routes(router, deps)
    return router
