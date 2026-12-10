import asyncio
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import comtypes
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

SESSION_CACHE_TTL_S = 2.0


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
        self._cached_sessions: list[AudioSession] = []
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
                return self._apply_master(step, ctx.delta)
            case ActiveAudioTarget():
                proc = ctx.active_process.lower()
                if (
                    proc
                    and proc != GLOBAL_APP_PROCESS
                    and (sessions := self._find_process_sessions(proc))
                ):
                    return self._apply_process(sessions, step, ctx.delta)
                return self._apply_master(step, ctx.delta)
            case ProcessAudioTarget(process=process):
                sessions = self._find_process_sessions(process.lower())
                if not sessions:
                    return FeedbackPayload(text="No audio", ok=False)
                return self._apply_process(sessions, step, ctx.delta)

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

    def _get_sessions(self) -> list[AudioSession]:
        now = time.monotonic()
        if now >= self._cache_expires_at:
            self._cached_sessions = AudioUtilities.GetAllSessions()
            self._cache_expires_at = now + SESSION_CACHE_TTL_S
        return self._cached_sessions

    def _find_process_sessions(self, process_name: str) -> list[AudioSession]:
        return [
            session
            for session in self._get_sessions()
            if session.Process and session.Process.name().lower() == process_name
        ]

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
