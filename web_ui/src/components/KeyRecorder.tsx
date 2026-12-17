import { useEffect, useState } from "react";

const MODIFIER_KEYS = new Set(["Control", "Shift", "Alt", "Meta"]);

const BROWSER_KEY_MAP: Record<string, string> = {
  Control: "ctrl",
  Shift: "shift",
  Alt: "alt",
  Meta: "win",
  Tab: "tab",
  Enter: "enter",
  Escape: "esc",
  " ": "space",
  Backspace: "backspace",
  Delete: "delete",
  ArrowUp: "up",
  ArrowDown: "down",
  ArrowLeft: "left",
  ArrowRight: "right",
  MediaPlayPause: "media_play_pause",
  MediaTrackNext: "media_next",
  MediaTrackPrevious: "media_previous",
  AudioVolumeUp: "media_volume_up",
  AudioVolumeDown: "media_volume_down",
  AudioVolumeMute: "media_volume_mute",
};

const TAP_PRESETS = [
  "media_play_pause",
  "media_next",
  "media_previous",
  "media_volume_up",
  "media_volume_down",
  "media_volume_mute",
  "tab",
  "esc",
  "win",
] as const;

const COMBO_PRESETS: ReadonlyArray<{ label: string; keys: string[] }> = [
  { label: "ctrl + t", keys: ["ctrl", "t"] },
  { label: "ctrl + w", keys: ["ctrl", "w"] },
  { label: "ctrl + tab", keys: ["ctrl", "tab"] },
  { label: "ctrl + shift + tab", keys: ["ctrl", "shift", "tab"] },
  { label: "alt + tab", keys: ["alt", "tab"] },
];

function normalizeKey(e: KeyboardEvent): string | null {
  if (e.key in BROWSER_KEY_MAP) {
    return BROWSER_KEY_MAP[e.key];
  }
  if (/^F([1-9]|1[0-2])$/.test(e.key)) {
    return e.key.toLowerCase();
  }
  if (e.code.startsWith("Key") && e.code.length === 4) {
    return e.code[3].toLowerCase();
  }
  if (e.code.startsWith("Digit") && e.code.length === 6) {
    return e.code[5];
  }
  if (e.key.length === 1) {
    return e.key.toLowerCase();
  }
  return null;
}

interface TapRecorderProps {
  mode: "tap";
  value: string;
  onChange: (key: string) => void;
}

interface ComboRecorderProps {
  mode: "combo";
  value: string[];
  onChange: (keys: string[]) => void;
}

type Props = TapRecorderProps | ComboRecorderProps;

/** Captures physical keyboard presses into backend key names without free-text input. */
export function KeyRecorder(props: Props) {
  const [recording, setRecording] = useState(false);

  useEffect(() => {
    if (!recording) return;

    const onKeyDown = (e: KeyboardEvent) => {
      e.preventDefault();
      e.stopPropagation();

      if (props.mode === "tap") {
        const key = normalizeKey(e);
        if (key) {
          props.onChange(key);
          setRecording(false);
        }
        return;
      }

      // Wait for a non-modifier key so combos capture modifiers + final key together.
      if (MODIFIER_KEYS.has(e.key)) {
        return;
      }
      const key = normalizeKey(e);
      if (!key) return;

      const keys: string[] = [];
      if (e.ctrlKey) keys.push("ctrl");
      if (e.shiftKey) keys.push("shift");
      if (e.altKey) keys.push("alt");
      if (e.metaKey) keys.push("win");
      keys.push(key);

      props.onChange(keys);
      setRecording(false);
    };

    window.addEventListener("keydown", onKeyDown, true);
    return () => window.removeEventListener("keydown", onKeyDown, true);
  }, [recording, props]);

  const displayValue =
    props.mode === "tap" ? props.value || "none" : props.value.join(" + ") || "none";

  return (
    <>
      <span className={`key-readout ${recording ? "is-recording" : ""}`}>
        {recording ? "Press key…" : displayValue}
      </span>
      <button type="button" className="btn btn--sm" onClick={() => setRecording((r) => !r)}>
        {recording ? "Cancel" : "Record"}
      </button>

      {props.mode === "tap" ? (
        <select
          value=""
          onChange={(e) => {
            if (e.target.value) props.onChange(e.target.value);
          }}
        >
          <option value="">Special key…</option>
          {TAP_PRESETS.map((k) => (
            <option key={k} value={k}>
              {k}
            </option>
          ))}
        </select>
      ) : (
        <select
          value=""
          onChange={(e) => {
            const preset = COMBO_PRESETS.find((p) => p.label === e.target.value);
            if (preset) props.onChange([...preset.keys]);
          }}
        >
          <option value="">Preset combo…</option>
          {COMBO_PRESETS.map((p) => (
            <option key={p.label} value={p.label}>
              {p.label}
            </option>
          ))}
        </select>
      )}
    </>
  );
}
