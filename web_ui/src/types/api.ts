export type ControlType = "green" | "red" | "encoder";
export type GestureType = "short" | "long" | "double" | "rotate" | "rotate_cw" | "rotate_ccw";
export type AppMode = "APP" | "HOME" | "SPOTIFY" | "POMODORO";

export type PluginName = "keyboard" | "audio" | "delay";
export type KeyboardAction = "tap" | "combo" | "text";
export type AudioAction =
  | "change_volume"
  | "set_volume"
  | "toggle_mute"
  | "set_mute"
  | "play_pause"
  | "next"
  | "previous";
export type DelayAction = "sleep";
export type ActionName = KeyboardAction | AudioAction | DelayAction;

export type TriggerType = "profile:enter" | "profile:exit" | "profile:rescan";

export const TRIGGER_OPTIONS: ReadonlyArray<{ value: TriggerType; label: string }> = [
  { value: "profile:enter", label: "Profile enter (switch to profile)" },
  { value: "profile:exit", label: "Profile exit (leave profile)" },
  { value: "profile:rescan", label: "Profile rescan (tap active card again)" },
];

export type AudioTarget =
  | { kind: "active" }
  | { kind: "master" }
  | { kind: "process"; process: string };

export const AUDIO_SPECIAL_TARGETS = [
  { value: "active", label: "Active window" },
  { value: "master", label: "System master" },
] as const;

export interface KeyboardTapStep {
  plugin: "keyboard";
  action: "tap";
  params: { key: string };
}

export interface KeyboardComboStep {
  plugin: "keyboard";
  action: "combo";
  params: { keys: string[] };
}

export interface KeyboardTextStep {
  plugin: "keyboard";
  action: "text";
  params: { text: string };
}

export interface AudioChangeVolumeStep {
  plugin: "audio";
  action: "change_volume";
  params: { target: AudioTarget; step: number; delta?: number };
}

export interface AudioSetVolumeStep {
  plugin: "audio";
  action: "set_volume";
  params: { target: AudioTarget; level: number };
}

export interface AudioToggleMuteStep {
  plugin: "audio";
  action: "toggle_mute";
  params: { target: AudioTarget };
}

export interface AudioSetMuteStep {
  plugin: "audio";
  action: "set_mute";
  params: { target: AudioTarget; muted: boolean };
}

export interface AudioPlayPauseStep {
  plugin: "audio";
  action: "play_pause";
  params: { target: AudioTarget };
}

export interface AudioNextStep {
  plugin: "audio";
  action: "next";
  params: { target: AudioTarget };
}

export interface AudioPreviousStep {
  plugin: "audio";
  action: "previous";
  params: { target: AudioTarget };
}

export interface DelaySleepStep {
  plugin: "delay";
  action: "sleep";
  params: { ms: number };
}

export type KeyboardStep = KeyboardTapStep | KeyboardComboStep | KeyboardTextStep;
export type AudioStep =
  | AudioChangeVolumeStep
  | AudioSetVolumeStep
  | AudioToggleMuteStep
  | AudioSetMuteStep
  | AudioPlayPauseStep
  | AudioNextStep
  | AudioPreviousStep;
export type DelayStep = DelaySleepStep;
export type ActionStep = KeyboardStep | AudioStep | DelayStep;

export interface BrokerSettings {
  host: string;
  port: number;
}

export interface DaemonStatus {
  mqtt_connected: boolean;
  pi_online: boolean;
  pi_mode: AppMode;
  broker_host: string;
  broker_port: number;
  active_profile_id: number;
  active_profile: string;
  active_app: string;
  active_process: string;
  last_rfid_uid: string | null;
}

export interface Profile {
  id: number;
  name: string;
  rfid_uid: string | null;
  is_default: boolean;
}

export interface ProfileInput {
  name: string;
  rfid_uid: string | null;
  is_default: boolean;
}

export interface AppConfig {
  id: number;
  process_name: string;
  display_name: string;
}

export interface AppInput {
  process_name: string;
  display_name: string;
}

export interface Mapping {
  id: number;
  profile_id: number;
  app_id: number;
  control: ControlType;
  gesture: GestureType;
  label: string;
  steps: ActionStep[];
}

export interface MappingInput {
  profile_id: number;
  app_id: number;
  control: ControlType;
  gesture: GestureType;
  label: string;
  steps: ActionStep[];
}

export interface Automation {
  id: number;
  profile_id: number | null;
  trigger: TriggerType;
  enabled: boolean;
  steps: ActionStep[];
}

export interface AutomationInput {
  profile_id: number | null;
  trigger: TriggerType;
  enabled: boolean;
  steps: ActionStep[];
}

export type WsMessage =
  | { event: "status"; data: DaemonStatus }
  | { event: "rfid"; data: { uid: string } };
