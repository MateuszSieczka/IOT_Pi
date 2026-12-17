import type { ActionStep, AudioTarget, PluginName } from "./api";

export type StepOf<P extends PluginName> = Extract<ActionStep, { plugin: P }>;

type StepTemplates = {
  [P in PluginName]: { [A in StepOf<P>["action"]]: Extract<StepOf<P>, { action: A }> };
};

export const DEFAULT_AUDIO_TARGET: AudioTarget = { kind: "active" };

/**
 * Every macro step as it looks when just added; menus of plugins and actions come from this table.
 * The first action of a plugin is the one chosen together with the plugin.
 */
export const STEP_TEMPLATES: StepTemplates = {
  keyboard: {
    combo: { plugin: "keyboard", action: "combo", params: { keys: ["ctrl", "c"] } },
    tap: { plugin: "keyboard", action: "tap", params: { key: "media_play_pause" } },
    text: { plugin: "keyboard", action: "text", params: { text: "" } },
  },
  audio: {
    toggle_mute: {
      plugin: "audio",
      action: "toggle_mute",
      params: { target: DEFAULT_AUDIO_TARGET },
    },
    set_mute: {
      plugin: "audio",
      action: "set_mute",
      params: { target: DEFAULT_AUDIO_TARGET, muted: true },
    },
    change_volume: {
      plugin: "audio",
      action: "change_volume",
      params: { target: DEFAULT_AUDIO_TARGET, step: 0.05, delta: 1 },
    },
    set_volume: {
      plugin: "audio",
      action: "set_volume",
      params: { target: DEFAULT_AUDIO_TARGET, level: 0.5 },
    },
    play_pause: { plugin: "audio", action: "play_pause", params: { target: DEFAULT_AUDIO_TARGET } },
    next: { plugin: "audio", action: "next", params: { target: DEFAULT_AUDIO_TARGET } },
    previous: { plugin: "audio", action: "previous", params: { target: DEFAULT_AUDIO_TARGET } },
  },
  delay: {
    sleep: { plugin: "delay", action: "sleep", params: { ms: 150 } },
  },
};

export function templatesOf(plugin: PluginName): ActionStep[] {
  return Object.values(STEP_TEMPLATES[plugin]);
}
