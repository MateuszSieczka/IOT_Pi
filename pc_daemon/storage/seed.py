from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pc_daemon.models import GLOBAL_APP_PROCESS, TriggerType
from pc_daemon.steps import (
    ActionStep,
    AudioChangeVolumeStep,
    AudioSetMuteStep,
    AudioTargetParams,
    AudioToggleMuteStep,
    ChangeVolumeParams,
    ComboParams,
    DelaySleepStep,
    KeyboardComboStep,
    KeyboardTapStep,
    ProcessAudioTarget,
    SetMuteParams,
    SleepParams,
    SpecialKey,
    TapParams,
)
from pc_daemon.storage.orm import AppORM, AutomationORM, MappingORM, ProfileORM
from shared.protocol import ControlType, GestureType


def _dump(*steps: ActionStep) -> list[dict[str, Any]]:
    return [step.model_dump(mode="json") for step in steps]


def seed_if_empty(session: Session) -> None:
    """Populate default profiles, apps, mappings, and automations on first run."""
    if (session.scalar(select(func.count(ProfileORM.id))) or 0) > 0:
        return

    default_profile = ProfileORM(name="Default", rfid_uid="SIM-DEFAULT", is_default=True)
    work_profile = ProfileORM(name="Work", rfid_uid="SIM-WORK", is_default=False)
    session.add_all([default_profile, work_profile])

    app_global = AppORM(process_name=GLOBAL_APP_PROCESS, display_name="Desktop")
    app_chrome = AppORM(process_name="chrome.exe", display_name="Chrome")
    app_spotify = AppORM(process_name="spotify.exe", display_name="Spotify")
    app_code = AppORM(process_name="code.exe", display_name="VS Code")
    app_discord = AppORM(process_name="discord.exe", display_name="Discord")
    session.add_all([app_global, app_chrome, app_spotify, app_code, app_discord])
    session.flush()

    session.add_all(
        [
            # Default profile - global fallback
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_global.id,
                control=ControlType.GREEN.value,
                gesture=GestureType.SHORT.value,
                label="Play",
                steps=_dump(KeyboardTapStep(params=TapParams(key=SpecialKey.MEDIA_PLAY_PAUSE))),
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_global.id,
                control=ControlType.GREEN.value,
                gesture=GestureType.DOUBLE.value,
                label="Next",
                steps=_dump(KeyboardTapStep(params=TapParams(key=SpecialKey.MEDIA_NEXT))),
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_global.id,
                control=ControlType.RED.value,
                gesture=GestureType.SHORT.value,
                label="Mute",
                steps=_dump(AudioToggleMuteStep()),
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_global.id,
                control=ControlType.ENCODER.value,
                gesture=GestureType.ROTATE.value,
                label="Vol",
                steps=_dump(AudioChangeVolumeStep(params=ChangeVolumeParams(step=0.05))),
            ),
            # Default profile - Chrome
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_chrome.id,
                control=ControlType.GREEN.value,
                gesture=GestureType.SHORT.value,
                label="NewTab",
                steps=_dump(KeyboardComboStep(params=ComboParams(keys=(SpecialKey.CTRL, "t")))),
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_chrome.id,
                control=ControlType.RED.value,
                gesture=GestureType.SHORT.value,
                label="Close",
                steps=_dump(KeyboardComboStep(params=ComboParams(keys=(SpecialKey.CTRL, "w")))),
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_chrome.id,
                control=ControlType.ENCODER.value,
                gesture=GestureType.ROTATE_CW.value,
                label="Tabs",
                steps=_dump(
                    KeyboardComboStep(params=ComboParams(keys=(SpecialKey.CTRL, SpecialKey.TAB)))
                ),
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_chrome.id,
                control=ControlType.ENCODER.value,
                gesture=GestureType.ROTATE_CCW.value,
                label="Tabs",
                steps=_dump(
                    KeyboardComboStep(
                        params=ComboParams(keys=(SpecialKey.CTRL, SpecialKey.SHIFT, SpecialKey.TAB))
                    )
                ),
            ),
            # Default profile - Spotify
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_spotify.id,
                control=ControlType.GREEN.value,
                gesture=GestureType.SHORT.value,
                label="Play",
                steps=_dump(KeyboardTapStep(params=TapParams(key=SpecialKey.MEDIA_PLAY_PAUSE))),
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_spotify.id,
                control=ControlType.RED.value,
                gesture=GestureType.SHORT.value,
                label="Mute",
                steps=_dump(
                    AudioToggleMuteStep(
                        params=AudioTargetParams(target=ProcessAudioTarget(process="spotify.exe"))
                    )
                ),
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_spotify.id,
                control=ControlType.ENCODER.value,
                gesture=GestureType.ROTATE.value,
                label="Vol",
                steps=_dump(
                    AudioChangeVolumeStep(
                        params=ChangeVolumeParams(
                            target=ProcessAudioTarget(process="spotify.exe"), step=0.05
                        )
                    )
                ),
            ),
            # Default profile - VS Code
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_code.id,
                control=ControlType.GREEN.value,
                gesture=GestureType.SHORT.value,
                label="Save",
                steps=_dump(KeyboardComboStep(params=ComboParams(keys=(SpecialKey.CTRL, "s")))),
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_code.id,
                control=ControlType.GREEN.value,
                gesture=GestureType.LONG.value,
                label="Fmt+Sv",
                steps=_dump(
                    KeyboardComboStep(
                        params=ComboParams(keys=(SpecialKey.SHIFT, SpecialKey.ALT, "f"))
                    ),
                    DelaySleepStep(params=SleepParams(ms=150)),
                    KeyboardComboStep(params=ComboParams(keys=(SpecialKey.CTRL, "s"))),
                ),
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_code.id,
                control=ControlType.RED.value,
                gesture=GestureType.SHORT.value,
                label="Term",
                steps=_dump(KeyboardComboStep(params=ComboParams(keys=(SpecialKey.CTRL, "`")))),
            ),
            # Work profile
            MappingORM(
                profile_id=work_profile.id,
                app_id=app_global.id,
                control=ControlType.GREEN.value,
                gesture=GestureType.SHORT.value,
                label="MuteMic",
                steps=_dump(
                    KeyboardComboStep(
                        params=ComboParams(keys=(SpecialKey.CTRL, SpecialKey.SHIFT, "m"))
                    )
                ),
            ),
            MappingORM(
                profile_id=work_profile.id,
                app_id=app_global.id,
                control=ControlType.RED.value,
                gesture=GestureType.SHORT.value,
                label="MuteApp",
                steps=_dump(AudioToggleMuteStep()),
            ),
            MappingORM(
                profile_id=work_profile.id,
                app_id=app_global.id,
                control=ControlType.ENCODER.value,
                gesture=GestureType.ROTATE.value,
                label="Vol",
                steps=_dump(AudioChangeVolumeStep(params=ChangeVolumeParams(step=0.04))),
            ),
            AutomationORM(
                profile_id=work_profile.id,
                trigger=TriggerType.PROFILE_ENTER.value,
                enabled=True,
                steps=_dump(
                    AudioSetMuteStep(
                        params=SetMuteParams(
                            target=ProcessAudioTarget(process="discord.exe"), muted=True
                        )
                    )
                ),
            ),
        ]
    )
    session.commit()
