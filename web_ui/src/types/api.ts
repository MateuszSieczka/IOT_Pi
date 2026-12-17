import type { components } from "./openapi.gen";

/** Short names for types generated from the OpenAPI schema of the PC daemon. */
type Schemas = components["schemas"];

export type TriggerType = Schemas["TriggerType"];

export type AudioTarget =
  | Schemas["ActiveAudioTarget"]
  | Schemas["MasterAudioTarget"]
  | Schemas["ProcessAudioTarget"];

export type KeyboardTapStep = Schemas["KeyboardTapStep"];
export type KeyboardComboStep = Schemas["KeyboardComboStep"];
export type KeyboardTextStep = Schemas["KeyboardTextStep"];
export type AudioChangeVolumeStep = Schemas["AudioChangeVolumeStep"];
export type AudioSetVolumeStep = Schemas["AudioSetVolumeStep"];
export type AudioToggleMuteStep = Schemas["AudioToggleMuteStep"];
export type AudioSetMuteStep = Schemas["AudioSetMuteStep"];
export type AudioPlayPauseStep = Schemas["AudioPlayPauseStep"];
export type AudioNextStep = Schemas["AudioNextStep"];
export type AudioPreviousStep = Schemas["AudioPreviousStep"];
export type DelaySleepStep = Schemas["DelaySleepStep"];

export type ActionStep = Schemas["MappingOut"]["steps"][number];
export type PluginName = ActionStep["plugin"];
export type ActionName = ActionStep["action"];

export type BrokerSettings = Schemas["BrokerSettingsDTO"];
export type PressureTrend = Schemas["PressureTrend"];
export type DaemonStatus = Schemas["StatusDTO"];
export type SpotifyAccount = Schemas["SpotifyAccountPayload"];
export type SpotifyAccountState = Schemas["SpotifyAccountState"];
export type Profile = Schemas["ProfileOut"];
export type ProfileInput = Schemas["ProfileIn"];
export type AppConfig = Schemas["AppOut"];
export type AppInput = Schemas["AppIn"];
export type Mapping = Schemas["MappingOut"];
export type MappingInput = Schemas["MappingIn"];
export type MappingSlot = MappingInput["slot"];
export type Automation = Schemas["AutomationOut"];
export type AutomationInput = Schemas["AutomationIn"];

/** WebSocket messages are not part of OpenAPI, but carry the same types. */
export type WsMessage =
  | { event: "status"; data: DaemonStatus }
  | { event: "rfid"; data: { uid: string } }
  | { event: "spotify_account"; data: SpotifyAccount };
