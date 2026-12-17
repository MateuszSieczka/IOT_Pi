import type { components } from "./openapi.gen";

type Schemas = components["schemas"];

// --- Generated API types (single source of truth: FastAPI OpenAPI -> openapi.gen.ts) ---

export type MappingSlot = Schemas["MappingSlot"];
export type AppMode = Schemas["AppMode"];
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
export type KeyboardAction = Extract<ActionStep, { plugin: "keyboard" }>["action"];
export type AudioAction = Extract<ActionStep, { plugin: "audio" }>["action"];
export type DelayAction = Extract<ActionStep, { plugin: "delay" }>["action"];
export type ActionName = ActionStep["action"];

export type BrokerSettings = Schemas["BrokerSettingsDTO"];
export type EnvironmentData = Schemas["EnvironmentPayload"];
export type SpotifyMood = Schemas["SpotifyMood"];
export type PressureTrend = Schemas["PressureTrend"];
export type VibeStatus = Schemas["VibeDTO"];
export type DaemonStatus = Schemas["StatusDTO"];
export type SpotifyAccount = Schemas["SpotifyAccountDTO"];
export type SpotifyAccountState = Schemas["SpotifyAccountState"];
export type Profile = Schemas["ProfileOut"];
export type ProfileInput = Schemas["ProfileIn"];
export type AppConfig = Schemas["AppOut"];
export type AppInput = Schemas["AppIn"];
export type Mapping = Schemas["MappingOut"];
export type MappingInput = Schemas["MappingIn"];
export type Automation = Schemas["AutomationOut"];
export type AutomationInput = Schemas["AutomationIn"];

// WebSocket envelope (not part of REST OpenAPI; payloads reuse generated types)
export type WsMessage =
  | { event: "status"; data: DaemonStatus }
  | { event: "rfid"; data: { uid: string } }
  | { event: "spotify_account"; data: SpotifyAccount };

// --- UI display metadata (checked exhaustively against generated union types) ---

export const RESERVED_SYSTEM_SLOTS: ReadonlySet<MappingSlot> = new Set(["red:long"]);

export const MAPPING_SLOT_LABELS: Record<MappingSlot, string> = {
  "green:short": "Green — short",
  "green:long": "Green — long",
  "green:double": "Green — double",
  "red:short": "Red — short",
  "red:long": "Red — long (system menu)",
  "red:double": "Red — double",
  "encoder:rotate": "Encoder — rotate",
  "encoder:rotate_cw": "Encoder — rotate CW",
  "encoder:rotate_ccw": "Encoder — rotate CCW",
};

export const MAPPING_SLOT_GROUPS: ReadonlyArray<{
  label: string;
  slots: ReadonlyArray<MappingSlot>;
}> = [
  { label: "Green button", slots: ["green:short", "green:long", "green:double"] },
  { label: "Red button", slots: ["red:short", "red:long", "red:double"] },
  { label: "Encoder", slots: ["encoder:rotate", "encoder:rotate_cw", "encoder:rotate_ccw"] },
];

export const TRIGGER_LABELS: Record<TriggerType, string> = {
  "profile:enter": "Profile enter (switch to profile)",
  "profile:exit": "Profile exit (leave profile)",
  "profile:rescan": "Profile rescan (tap active card again)",
};

export const TRIGGER_OPTIONS: ReadonlyArray<TriggerType> = [
  "profile:enter",
  "profile:exit",
  "profile:rescan",
];

export const AUDIO_SPECIAL_TARGETS = [
  { value: "active", label: "Active window" },
  { value: "master", label: "System master" },
] as const;
