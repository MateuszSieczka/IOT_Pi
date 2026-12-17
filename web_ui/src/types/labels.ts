import type {
  ActionStep,
  AppMode,
  MappingSlot,
  Mood,
  PluginName,
  TriggerType,
} from "./api";

export const MAPPING_SLOT_LABELS: Record<MappingSlot, string> = {
  "green:short": "Green — short",
  "green:long": "Green — long",
  "green:double": "Green — double",
  "red:short": "Red — short",
  "red:double": "Red — double",
  "encoder:rotate": "Encoder — rotate",
  "encoder:rotate_cw": "Encoder — rotate right",
  "encoder:rotate_ccw": "Encoder — rotate left",
};

export const MAPPING_SLOT_GROUPS: ReadonlyArray<{
  label: string;
  slots: ReadonlyArray<MappingSlot>;
}> = [
  { label: "Green button", slots: ["green:short", "green:long", "green:double"] },
  { label: "Red button (hold opens the app menu)", slots: ["red:short", "red:double"] },
  { label: "Encoder", slots: ["encoder:rotate", "encoder:rotate_cw", "encoder:rotate_ccw"] },
];

export const PLUGIN_LABELS: Record<PluginName, string> = {
  keyboard: "Keyboard",
  audio: "Audio",
  delay: "Delay",
};

export const ACTION_LABELS: Record<ActionStep["action"], string> = {
  combo: "Key combo",
  tap: "Press key",
  text: "Type text",
  toggle_mute: "Toggle mute",
  set_mute: "Set mute",
  change_volume: "Change volume",
  set_volume: "Set volume",
  play_pause: "Play / Pause",
  next: "Next track",
  previous: "Previous track",
  sleep: "Wait",
};

export const APP_MODE_LABELS: Record<AppMode, string> = {
  APP: "App",
  HOME: "Home",
  SPOTIFY: "Spotify",
  POMODORO: "Pomodoro",
};

export const MOOD_LABELS: Record<Mood, string> = {
  cozy: "Cozy",
  focus: "Focus",
  chill: "Chill",
  upbeat: "Upbeat",
  night: "Night",
};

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
