import type { components } from "./openapi.gen";

/** Short names for types generated from the OpenAPI schema of the PC daemon. */
type Schemas = components["schemas"];

export type TriggerType = Schemas["TriggerType"];

export type AudioTarget =
  | Schemas["ActiveAudioTarget"]
  | Schemas["MasterAudioTarget"]
  | Schemas["ProcessAudioTarget"];

export type ActionStep = Schemas["MappingOut"]["steps"][number];
export type PluginName = ActionStep["plugin"];

export type BrokerSettings = Schemas["BrokerSettingsDTO"];
export type ConnectionState = Schemas["ConnectionState"];
export type AppMode = Schemas["AppMode"];
export type Mood = Schemas["Mood"];
export type PressureTrend = Schemas["PressureTrend"];
export type DaemonStatus = Schemas["StatusDTO"];
export type SpotifyAccount = Schemas["SpotifyAccountPayload"];
export type SpotifyAccountState = Schemas["SpotifyAccountState"];
export type Profile = Schemas["Profile"];
export type Profiles = Schemas["ProfilesPayload"];
export type ProfileInput = Schemas["ProfileIn"];
export type AppConfig = Schemas["AppOut"];
export type AppInput = Schemas["AppIn"];
export type Mapping = Schemas["MappingOut"];
export type MappingInput = Schemas["MappingIn"];
export type MappingSlot = MappingInput["slot"];
export type Automation = Schemas["AutomationOut"];
export type AutomationInput = Schemas["AutomationIn"];

export type SocketState = "connecting" | "open" | "reconnecting";

export interface LiveSnapshot {
  status: DaemonStatus;
  profiles: Profiles | null;
  spotify_account: SpotifyAccount | null;
}

/** WebSocket messages are not part of OpenAPI, but carry the same types. */
export type WsMessage =
  | { event: "snapshot"; data: LiveSnapshot }
  | { event: "status"; data: DaemonStatus }
  | { event: "rfid"; data: { uid: string } }
  | { event: "profiles"; data: Profiles }
  | { event: "spotify_account"; data: SpotifyAccount };
