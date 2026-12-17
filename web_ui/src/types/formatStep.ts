import type { ActionStep, AppConfig, AudioTarget } from "../types/api";

const KEY_DISPLAY: Record<string, string> = {
  ctrl: "Ctrl",
  shift: "Shift",
  alt: "Alt",
  win: "Win",
  tab: "Tab",
  enter: "Enter",
  esc: "Esc",
  space: "Space",
  backspace: "Backspace",
  delete: "Del",
  up: "↑",
  down: "↓",
  left: "←",
  right: "→",
  media_play_pause: "Play / Pause",
  media_next: "Next track",
  media_previous: "Previous track",
  media_volume_up: "Volume +",
  media_volume_down: "Volume −",
  media_volume_mute: "Mute",
};

export function formatKey(key: string): string {
  if (key in KEY_DISPLAY) return KEY_DISPLAY[key];
  if (key.length === 1) return key.toUpperCase();
  if (/^f([1-9]|1[0-2])$/i.test(key)) return key.toUpperCase();
  return key;
}

function formatAudioTarget(target: AudioTarget | undefined, apps: AppConfig[]): string {
  if (!target || target.kind === "active") return "Active app";
  if (target.kind === "master") return "Master";
  const found = apps.find((a) => a.process_name === target.process);
  return found ? found.display_name : target.process;
}

/** Turn a macro action step into a concise, human-readable label. */
export function formatStep(step: ActionStep, apps: AppConfig[]): string {
  switch (step.plugin) {
    case "keyboard":
      switch (step.action) {
        case "combo":
          return step.params.keys.map(formatKey).join(" + ");
        case "tap":
          return formatKey(step.params.key);
        case "text": {
          const preview =
            step.params.text.length > 20 ? `${step.params.text.slice(0, 20)}…` : step.params.text;
          return `Type "${preview}"`;
        }
      }
      break;
    case "audio": {
      const target = formatAudioTarget(step.params?.target, apps);
      switch (step.action) {
        case "toggle_mute":
          return `Toggle mute · ${target}`;
        case "set_mute":
          return `${step.params.muted ? "Mute" : "Unmute"} · ${target}`;
        case "change_volume": {
          const pct = Math.round((step.params?.step ?? 0.05) * 100);
          return `Volume ±${pct}% · ${target}`;
        }
        case "set_volume": {
          const pct = Math.round(step.params.level * 100);
          return `Volume ${pct}% · ${target}`;
        }
        case "play_pause":
          return `Play / Pause · ${target}`;
        case "next":
          return `Next track · ${target}`;
        case "previous":
          return `Previous track · ${target}`;
      }
      break;
    }
    case "delay":
      return `Wait ${step.params?.ms ?? 0} ms`;
  }
}
