import asyncio
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Final

import comtypes
import psutil
from pycaw.pycaw import AudioUtilities
from pycaw.utils import AudioSession
from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSession as MediaSession,
)
from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager as MediaSessionManager,
)

from pc_daemon.models import GLOBAL_APP_PROCESS
from pc_daemon.plugins.base import ActionPlugin, ExecutionContext
from pc_daemon.steps import (
    ActiveAudioTarget,
    AudioChangeVolumeStep,
    AudioMediaStep,
    AudioNextStep,
    AudioPlayPauseStep,
    AudioPreviousStep,
    AudioSetMuteStep,
    AudioSetVolumeStep,
    AudioStep,
    AudioTarget,
    AudioToggleMuteStep,
    AudioVolumeStep,
    MasterAudioTarget,
    PluginName,
    ProcessAudioTarget,
)
from shared.protocol import FeedbackPayload

SESSION_CACHE_TTL_S: Final[float] = 2.0


def _init_com_thread() -> None:
    comtypes.CoInitialize()


def matches_media_session(process_name: str, app_user_model_id: str) -> bool:
    """Match an .exe name against a Windows SMTC AUMID (e.g. TIDALPlayer.exe -> com.squirrel.TIDAL)."""
    stem = process_name.lower().removesuffix(".exe")
    # Extract the app segment (after '\' path, '!' UWP suffix, or final '.' in reverse-DNS IDs).
    app_name = (
        app_user_model_id.lower()
        .removesuffix(".exe")
        .rsplit("\\", 1)[-1]
        .rsplit("!", 1)[-1]
        .rsplit(".", 1)[-1]
    )
    return bool(app_name) and (stem in app_name or app_name in stem)


def _apply_volume_step(
    step: AudioVolumeStep,
    delta: int | None,
    *,
    get_volume: Callable[[], float],
    set_volume: Callable[[float], None],
    get_mute: Callable[[], bool],
    set_mute: Callable[[bool], None],
    vol_prefix: str,
    muted_labels: tuple[str, str],
) -> FeedbackPayload:
    match step:
        case AudioChangeVolumeStep(params=p):
            ticks = delta if delta is not None else p.delta
            updated = max(0.0, min(1.0, get_volume() + p.step * ticks))
            set_volume(updated)
            return FeedbackPayload(text=f"{vol_prefix} {round(updated * 100)}%")
        case AudioSetVolumeStep(params=p):
            set_volume(p.level)
            return FeedbackPayload(text=f"{vol_prefix} {round(p.level * 100)}%")
        case AudioToggleMuteStep():
            muted = not get_mute()
            set_mute(muted)
            return FeedbackPayload(text=muted_labels[0] if muted else muted_labels[1])
        case AudioSetMuteStep(params=p):
            set_mute(p.muted)
            return FeedbackPayload(text=muted_labels[0] if p.muted else muted_labels[1])


class AudioPlugin(ActionPlugin[AudioStep]):
    """Controls Windows audio volume (pycaw) and media transport (WinRT SMTC)."""

    name = PluginName.AUDIO

    def __init__(self) -> None:
        # Dedicated single worker ensures COM apartment safety for pycaw and WinRT.
        self._executor = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="gizmo-audio",
            initializer=_init_com_thread,
        )
        self._cached_sessions: list[tuple[str, AudioSession]] = []
        self._cache_expires_at: float = 0.0

    def execute(self, step: AudioStep, ctx: ExecutionContext) -> FeedbackPayload | None:
        return self._executor.submit(self._run_in_com_thread, step, ctx).result()

    def close(self) -> None:
        self._executor.shutdown(wait=False)

    def _run_in_com_thread(self, step: AudioStep, ctx: ExecutionContext) -> FeedbackPayload | None:
        if isinstance(step, (AudioPlayPauseStep, AudioNextStep, AudioPreviousStep)):
            return asyncio.run(
                self._apply_media_transport(step, step.params.target, ctx.active_process)
            )

        match step.params.target:
            case MasterAudioTarget():
                return self._apply_master_with_retry(step, ctx.delta)
            case ActiveAudioTarget():
                proc = ctx.active_process.lower()
                if proc and proc != GLOBAL_APP_PROCESS:
                    result = self._apply_process_with_retry(proc, step, ctx.delta)
                    if result is not None:
                        return result
                return self._apply_master_with_retry(step, ctx.delta)
            case ProcessAudioTarget(process=process):
                result = self._apply_process_with_retry(process.lower(), step, ctx.delta)
                if result is None:
                    return FeedbackPayload(text="No audio", ok=False)
                return result

    async def _apply_media_transport(
        self,
        step: AudioMediaStep,
        target: AudioTarget,
        active_process: str,
    ) -> FeedbackPayload:
        manager = await MediaSessionManager.request_async()
        session = self._resolve_media_session(manager, target, active_process)
        if session is None:
            return FeedbackPayload(text="No media", ok=False)

        match step:
            case AudioPlayPauseStep():
                await session.try_toggle_play_pause_async()
                return FeedbackPayload(text="Play/Pause")
            case AudioNextStep():
                await session.try_skip_next_async()
                return FeedbackPayload(text="Next")
            case AudioPreviousStep():
                await session.try_skip_previous_async()
                return FeedbackPayload(text="Previous")

    def _find_media_session(
        self, manager: MediaSessionManager, process_name: str
    ) -> MediaSession | None:
        for session in manager.get_sessions():
            if matches_media_session(process_name, session.source_app_user_model_id):
                return session
        return None

    def _resolve_media_session(
        self,
        manager: MediaSessionManager,
        target: AudioTarget,
        active_process: str,
    ) -> MediaSession | None:
        """Select target SMTC session, falling back to current session only for ActiveAudioTarget."""
        match target:
            case MasterAudioTarget():
                return manager.get_current_session()
            case ActiveAudioTarget():
                proc = active_process.lower()
                if (
                    proc
                    and proc != GLOBAL_APP_PROCESS
                    and (session := self._find_media_session(manager, proc))
                ):
                    return session
                return manager.get_current_session()
            case ProcessAudioTarget(process=process):
                return self._find_media_session(manager, process.lower())

    def _enumerate_sessions(self) -> list[AudioSession]:
        return list(AudioUtilities.GetAllSessions())

    def _invalidate_cache(self) -> None:
        self._cached_sessions = []
        self._cache_expires_at = 0.0

    def _refresh_sessions(self) -> list[tuple[str, AudioSession]]:
        entries: list[tuple[str, AudioSession]] = []
        for session in self._enumerate_sessions():
            proc = session.Process
            if proc is None:
                continue
            try:
                name = str(proc.name()).lower()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
            entries.append((name, session))
        self._cached_sessions = entries
        self._cache_expires_at = time.monotonic() + SESSION_CACHE_TTL_S
        return entries

    def _find_process_sessions(
        self, process_name: str, *, allow_refresh: bool = True
    ) -> list[AudioSession]:
        was_expired = time.monotonic() >= self._cache_expires_at
        entries = self._refresh_sessions() if was_expired else self._cached_sessions
        sessions = [session for name, session in entries if name == process_name]
        if not sessions and allow_refresh and not was_expired:
            entries = self._refresh_sessions()
            sessions = [session for name, session in entries if name == process_name]
        return sessions

    def _apply_process_with_retry(
        self, process_name: str, step: AudioVolumeStep, delta: int | None
    ) -> FeedbackPayload | None:
        sessions = self._find_process_sessions(process_name)
        if not sessions:
            return None
        try:
            return self._apply_process(sessions, step, delta)
        except comtypes.COMError:
            self._invalidate_cache()
            refreshed = self._find_process_sessions(process_name, allow_refresh=False)
            if not refreshed:
                return None
            return self._apply_process(refreshed, step, delta)

    def _apply_master_with_retry(self, step: AudioVolumeStep, delta: int | None) -> FeedbackPayload:
        try:
            return self._apply_master(step, delta)
        except comtypes.COMError:
            self._invalidate_cache()
            return self._apply_master(step, delta)

    def _apply_process(
        self, sessions: list[AudioSession], step: AudioVolumeStep, delta: int | None
    ) -> FeedbackPayload:
        volumes = [s.SimpleAudioVolume for s in sessions]

        def set_vol(level: float) -> None:
            for vol in volumes:
                vol.SetMasterVolume(level, None)

        def set_mute(muted: bool) -> None:
            for vol in volumes:
                vol.SetMute(int(muted), None)

        return _apply_volume_step(
            step,
            delta,
            get_volume=lambda: float(volumes[0].GetMasterVolume()),
            set_volume=set_vol,
            get_mute=lambda: bool(volumes[0].GetMute()),
            set_mute=set_mute,
            vol_prefix="Vol",
            muted_labels=("Muted", "Unmuted"),
        )

    def _apply_master(self, step: AudioVolumeStep, delta: int | None) -> FeedbackPayload:
        speakers = AudioUtilities.GetSpeakers()
        if speakers is None:
            return FeedbackPayload(text="No audio", ok=False)
        endpoint = speakers.EndpointVolume
        return _apply_volume_step(
            step,
            delta,
            get_volume=lambda: float(endpoint.GetMasterVolumeLevelScalar()),
            set_volume=lambda level: endpoint.SetMasterVolumeLevelScalar(level, None),
            get_mute=lambda: bool(endpoint.GetMute()),
            set_mute=lambda muted: endpoint.SetMute(int(muted), None),
            vol_prefix="Sys",
            muted_labels=("Sys Mute", "Sys On"),
        )
