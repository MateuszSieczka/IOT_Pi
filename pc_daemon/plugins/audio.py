import asyncio
import re
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import comtypes
from pycaw.pycaw import AudioUtilities
from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager as MediaSessionManager,
)

from pc_daemon.models import GLOBAL_APP_PROCESS, AudioAction, AudioTarget, PluginName
from pc_daemon.plugins.base import ActionPlugin, ExecutionContext

SESSION_CACHE_TTL_S = 2.0
_MEDIA_ACTIONS = frozenset({AudioAction.PLAY_PAUSE, AudioAction.NEXT, AudioAction.PREVIOUS})


def _init_com_thread() -> None:
    comtypes.CoInitialize()


def matches_media_session(process_name: str, app_user_model_id: str) -> bool:
    stem = process_name.lower().removesuffix(".exe")
    app_id = app_user_model_id.lower()
    if stem in app_id:
        return True
    tokens = [tok for tok in re.split(r"[._!\\/\s-]+", app_id) if len(tok) >= 3]
    return any(tok in stem for tok in tokens)


class AudioPlugin(ActionPlugin):
    """Controls Windows audio volume (pycaw) and media transport (WinRT SMTC)."""

    name = PluginName.AUDIO.value

    def __init__(self) -> None:
        # Dedicated single worker ensures COM apartment safety for pycaw and WinRT.
        self._executor = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="gizmo-audio",
            initializer=_init_com_thread,
        )
        self._cached_sessions: list[Any] = []
        self._cache_expires_at: float = 0.0

    def execute(self, action: str, params: dict[str, Any], ctx: ExecutionContext) -> str | None:
        return self._executor.submit(
            self._run_in_com_thread, AudioAction(action), params, ctx
        ).result()

    def close(self) -> None:
        self._executor.shutdown(wait=False)

    def _run_in_com_thread(
        self,
        action: AudioAction,
        params: dict[str, Any],
        ctx: ExecutionContext,
    ) -> str | None:
        raw_target = str(params.get("target", AudioTarget.ACTIVE)).lower()

        if action in _MEDIA_ACTIONS:
            return asyncio.run(self._apply_media_transport(action, raw_target, ctx.active_process))

        target = ctx.active_process.lower() if raw_target == AudioTarget.ACTIVE else raw_target
        if target in (AudioTarget.MASTER, GLOBAL_APP_PROCESS, ""):
            return self._apply_master(action, params, ctx.delta)

        volumes = self._find_process_volumes(target)
        if not volumes:
            return self._apply_master(action, params, ctx.delta)
        return self._apply_process(volumes, action, params, ctx.delta)

    async def _apply_media_transport(
        self,
        action: AudioAction,
        raw_target: str,
        active_process: str,
    ) -> str:
        manager = await MediaSessionManager.request_async()
        session = self._resolve_media_session(manager, raw_target, active_process)
        if session is None:
            return "No media"

        match action:
            case AudioAction.PLAY_PAUSE:
                await session.try_toggle_play_pause_async()
                return "Play/Pause"
            case AudioAction.NEXT:
                await session.try_skip_next_async()
                return "Next"
            case AudioAction.PREVIOUS:
                await session.try_skip_previous_async()
                return "Previous"
            case _:
                raise ValueError(f"Unsupported media action: {action!r}")

    def _resolve_media_session(
        self,
        manager: Any,
        raw_target: str,
        active_process: str,
    ) -> Any:
        if raw_target in (AudioTarget.MASTER, GLOBAL_APP_PROCESS, ""):
            return manager.get_current_session()

        target_proc = active_process.lower() if raw_target == AudioTarget.ACTIVE else raw_target
        if target_proc and target_proc != GLOBAL_APP_PROCESS:
            for session in manager.get_sessions():
                if matches_media_session(target_proc, session.source_app_user_model_id):
                    return session

        # If target is 'active' and focused window is not a media player, control current SMTC session.
        if raw_target == AudioTarget.ACTIVE:
            return manager.get_current_session()
        return None

    def _get_sessions(self) -> list[Any]:
        now = time.monotonic()
        if now >= self._cache_expires_at:
            self._cached_sessions = AudioUtilities.GetAllSessions()
            self._cache_expires_at = now + SESSION_CACHE_TTL_S
        return self._cached_sessions

    def _find_process_volumes(self, process_name: str) -> list[Any]:
        return [
            session.SimpleAudioVolume
            for session in self._get_sessions()
            if session.Process and session.Process.name().lower() == process_name
        ]

    def _apply_process(
        self,
        volumes: list[Any],
        action: AudioAction,
        params: dict[str, Any],
        delta: int,
    ) -> str:
        match action:
            case AudioAction.CHANGE_VOLUME:
                step = float(params.get("step", 0.05))
                ticks = delta if delta != 0 else int(params.get("delta", 1))
                current = volumes[0].GetMasterVolume()
                updated = max(0.0, min(1.0, current + step * ticks))
                for vol in volumes:
                    vol.SetMasterVolume(updated, None)
                return f"Vol {round(updated * 100)}%"
            case AudioAction.SET_VOLUME:
                level = max(0.0, min(1.0, float(params["level"])))
                for vol in volumes:
                    vol.SetMasterVolume(level, None)
                return f"Vol {round(level * 100)}%"
            case AudioAction.TOGGLE_MUTE:
                muted = not bool(volumes[0].GetMute())
                for vol in volumes:
                    vol.SetMute(int(muted), None)
                return "Muted" if muted else "Unmuted"
            case AudioAction.SET_MUTE:
                muted = bool(params["muted"])
                for vol in volumes:
                    vol.SetMute(int(muted), None)
                return "Muted" if muted else "Unmuted"
            case _:
                raise ValueError(f"Unsupported process volume action: {action!r}")

    def _apply_master(self, action: AudioAction, params: dict[str, Any], delta: int) -> str:
        speakers = AudioUtilities.GetSpeakers()
        if speakers is None:
            return "No audio"
        endpoint = speakers.EndpointVolume
        match action:
            case AudioAction.CHANGE_VOLUME:
                step = float(params.get("step", 0.05))
                ticks = delta if delta != 0 else int(params.get("delta", 1))
                current = endpoint.GetMasterVolumeLevelScalar()
                updated = max(0.0, min(1.0, current + step * ticks))
                endpoint.SetMasterVolumeLevelScalar(updated, None)
                return f"Sys {round(updated * 100)}%"
            case AudioAction.SET_VOLUME:
                level = max(0.0, min(1.0, float(params["level"])))
                endpoint.SetMasterVolumeLevelScalar(level, None)
                return f"Sys {round(level * 100)}%"
            case AudioAction.TOGGLE_MUTE:
                muted = not bool(endpoint.GetMute())
                endpoint.SetMute(int(muted), None)
                return "Sys Mute" if muted else "Sys On"
            case AudioAction.SET_MUTE:
                muted = bool(params["muted"])
                endpoint.SetMute(int(muted), None)
                return "Sys Mute" if muted else "Sys On"
            case _:
                raise ValueError(f"Unsupported master volume action: {action!r}")
