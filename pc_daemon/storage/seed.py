from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pc_daemon.models import (
    GLOBAL_APP_PROCESS,
    AudioAction,
    AudioTarget,
    DelayAction,
    KeyboardAction,
    PluginName,
    TriggerType,
)
from pc_daemon.storage.orm import AppORM, AutomationORM, MappingORM, ProfileORM
from shared.protocol import ControlType, GestureType


def _step(plugin: PluginName, action: str, **params: object) -> dict[str, object]:
    return {"plugin": plugin.value, "action": action, "params": params}


def seed_if_empty(session: Session) -> None:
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
                steps_json=[
                    _step(PluginName.KEYBOARD, KeyboardAction.TAP.value, key="media_play_pause")
                ],
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_global.id,
                control=ControlType.GREEN.value,
                gesture=GestureType.DOUBLE.value,
                label="Next",
                steps_json=[_step(PluginName.KEYBOARD, KeyboardAction.TAP.value, key="media_next")],
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_global.id,
                control=ControlType.RED.value,
                gesture=GestureType.SHORT.value,
                label="Mute",
                steps_json=[
                    _step(
                        PluginName.AUDIO,
                        AudioAction.TOGGLE_MUTE.value,
                        target=AudioTarget.ACTIVE.value,
                    )
                ],
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_global.id,
                control=ControlType.ENCODER.value,
                gesture=GestureType.ROTATE.value,
                label="Vol",
                steps_json=[
                    _step(
                        PluginName.AUDIO,
                        AudioAction.CHANGE_VOLUME.value,
                        target=AudioTarget.ACTIVE.value,
                        step=0.05,
                    )
                ],
            ),
            # Default profile - Chrome
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_chrome.id,
                control=ControlType.GREEN.value,
                gesture=GestureType.SHORT.value,
                label="NewTab",
                steps_json=[
                    _step(PluginName.KEYBOARD, KeyboardAction.COMBO.value, keys=["ctrl", "t"])
                ],
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_chrome.id,
                control=ControlType.RED.value,
                gesture=GestureType.SHORT.value,
                label="Close",
                steps_json=[
                    _step(PluginName.KEYBOARD, KeyboardAction.COMBO.value, keys=["ctrl", "w"])
                ],
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_chrome.id,
                control=ControlType.ENCODER.value,
                gesture=GestureType.ROTATE_CW.value,
                label="Tabs",
                steps_json=[
                    _step(PluginName.KEYBOARD, KeyboardAction.COMBO.value, keys=["ctrl", "tab"])
                ],
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_chrome.id,
                control=ControlType.ENCODER.value,
                gesture=GestureType.ROTATE_CCW.value,
                label="Tabs",
                steps_json=[
                    _step(
                        PluginName.KEYBOARD,
                        KeyboardAction.COMBO.value,
                        keys=["ctrl", "shift", "tab"],
                    )
                ],
            ),
            # Default profile - Spotify
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_spotify.id,
                control=ControlType.GREEN.value,
                gesture=GestureType.SHORT.value,
                label="Play",
                steps_json=[
                    _step(PluginName.KEYBOARD, KeyboardAction.TAP.value, key="media_play_pause")
                ],
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_spotify.id,
                control=ControlType.RED.value,
                gesture=GestureType.SHORT.value,
                label="Mute",
                steps_json=[
                    _step(PluginName.AUDIO, AudioAction.TOGGLE_MUTE.value, target="spotify.exe")
                ],
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_spotify.id,
                control=ControlType.ENCODER.value,
                gesture=GestureType.ROTATE.value,
                label="Vol",
                steps_json=[
                    _step(
                        PluginName.AUDIO,
                        AudioAction.CHANGE_VOLUME.value,
                        target="spotify.exe",
                        step=0.05,
                    )
                ],
            ),
            # Default profile - VS Code
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_code.id,
                control=ControlType.GREEN.value,
                gesture=GestureType.SHORT.value,
                label="Save",
                steps_json=[
                    _step(PluginName.KEYBOARD, KeyboardAction.COMBO.value, keys=["ctrl", "s"])
                ],
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_code.id,
                control=ControlType.GREEN.value,
                gesture=GestureType.LONG.value,
                label="Fmt+Sv",
                steps_json=[
                    _step(
                        PluginName.KEYBOARD, KeyboardAction.COMBO.value, keys=["shift", "alt", "f"]
                    ),
                    _step(PluginName.DELAY, DelayAction.SLEEP.value, ms=150),
                    _step(PluginName.KEYBOARD, KeyboardAction.COMBO.value, keys=["ctrl", "s"]),
                ],
            ),
            MappingORM(
                profile_id=default_profile.id,
                app_id=app_code.id,
                control=ControlType.RED.value,
                gesture=GestureType.SHORT.value,
                label="Term",
                steps_json=[
                    _step(PluginName.KEYBOARD, KeyboardAction.COMBO.value, keys=["ctrl", "`"])
                ],
            ),
            # Work profile
            MappingORM(
                profile_id=work_profile.id,
                app_id=app_global.id,
                control=ControlType.GREEN.value,
                gesture=GestureType.SHORT.value,
                label="MuteMic",
                steps_json=[
                    _step(
                        PluginName.KEYBOARD, KeyboardAction.COMBO.value, keys=["ctrl", "shift", "m"]
                    )
                ],
            ),
            MappingORM(
                profile_id=work_profile.id,
                app_id=app_global.id,
                control=ControlType.RED.value,
                gesture=GestureType.SHORT.value,
                label="MuteApp",
                steps_json=[
                    _step(
                        PluginName.AUDIO,
                        AudioAction.TOGGLE_MUTE.value,
                        target=AudioTarget.ACTIVE.value,
                    )
                ],
            ),
            MappingORM(
                profile_id=work_profile.id,
                app_id=app_global.id,
                control=ControlType.ENCODER.value,
                gesture=GestureType.ROTATE.value,
                label="Vol",
                steps_json=[
                    _step(
                        PluginName.AUDIO,
                        AudioAction.CHANGE_VOLUME.value,
                        target=AudioTarget.ACTIVE.value,
                        step=0.04,
                    )
                ],
            ),
            AutomationORM(
                profile_id=work_profile.id,
                trigger=TriggerType.PROFILE_ENTER.value,
                enabled=True,
                steps_json=[
                    _step(
                        PluginName.AUDIO,
                        AudioAction.SET_MUTE.value,
                        target="discord.exe",
                        muted=True,
                    )
                ],
            ),
        ]
    )
    session.commit()
