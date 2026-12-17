import type { MappingSlot, TriggerType } from "./api";

export const MAPPING_SLOT_LABELS: Record<MappingSlot, string> = {
  "green:short": "Green — short",
  "green:long": "Green — long",
  "green:double": "Green — double",
  "red:short": "Red — short",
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
  { label: "Red button (hold opens the app menu)", slots: ["red:short", "red:double"] },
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
