import {
  AUDIO_SPECIAL_TARGETS,
  type ActionName,
  type ActionStep,
  type AppConfig,
  type PluginName,
} from "../types/api";
import { KeyRecorder } from "./KeyRecorder";

interface Props {
  steps: ActionStep[];
  apps: AppConfig[];
  onChange: (steps: ActionStep[]) => void;
}

const DEFAULT_ACTIONS: Record<PluginName, { action: ActionName; params: Record<string, unknown> }> = {
  keyboard: { action: "combo", params: { keys: ["ctrl", "c"] } },
  audio: { action: "toggle_mute", params: { target: "active" } },
  delay: { action: "sleep", params: { ms: 150 } },
};

const ACTIONS_BY_PLUGIN: Record<PluginName, ActionName[]> = {
  keyboard: ["tap", "combo", "text"],
  audio: ["change_volume", "set_volume", "toggle_mute", "set_mute", "play_pause", "next", "previous"],
  delay: ["sleep"],
};

const DEFAULT_PARAMS_BY_ACTION: Record<ActionName, Record<string, unknown>> = {
  tap: { key: "media_play_pause" },
  combo: { keys: ["ctrl", "c"] },
  text: { text: "" },
  change_volume: { target: "active", step: 0.05 },
  set_volume: { target: "active", level: 0.5 },
  toggle_mute: { target: "active" },
  set_mute: { target: "active", muted: true },
  play_pause: { target: "active" },
  next: { target: "active" },
  previous: { target: "active" },
  sleep: { ms: 150 },
};

export function StepEditor({ steps, apps, onChange }: Props) {
  const updateStep = (idx: number, patch: Partial<ActionStep>) => {
    const next = steps.map((s, i) => (i === idx ? { ...s, ...patch } : s));
    onChange(next);
  };

  const changePlugin = (idx: number, plugin: PluginName) => {
    const preset = DEFAULT_ACTIONS[plugin];
    updateStep(idx, { plugin, action: preset.action, params: { ...preset.params } });
  };

  const changeAction = (idx: number, action: ActionName) => {
    updateStep(idx, { action, params: { ...DEFAULT_PARAMS_BY_ACTION[action] } });
  };

  const removeStep = (idx: number) => {
    if (steps.length <= 1) return;
    onChange(steps.filter((_, i) => i !== idx));
  };

  const addStep = () => {
    onChange([...steps, { plugin: "keyboard", action: "tap", params: { key: "media_play_pause" } }]);
  };

  return (
    <div>
      {steps.map((step, idx) => (
        <div className="row" key={idx}>
          <span>#{idx + 1}</span>
          <select
            value={step.plugin}
            onChange={(e) => changePlugin(idx, e.target.value as PluginName)}
          >
            <option value="keyboard">keyboard</option>
            <option value="audio">audio</option>
            <option value="delay">delay</option>
          </select>

          <select
            value={step.action}
            onChange={(e) => changeAction(idx, e.target.value as ActionName)}
          >
            {ACTIONS_BY_PLUGIN[step.plugin].map((act) => (
              <option key={act} value={act}>
                {act}
              </option>
            ))}
          </select>

          <StepParamsInput
            step={step}
            apps={apps}
            onChange={(params) => updateStep(idx, { params })}
          />

          <button type="button" onClick={() => removeStep(idx)} disabled={steps.length <= 1}>
            x
          </button>
        </div>
      ))}
      <button type="button" onClick={addStep}>
        + Add step
      </button>
    </div>
  );
}

function StepParamsInput({
  step,
  apps,
  onChange,
}: {
  step: ActionStep;
  apps: AppConfig[];
  onChange: (params: Record<string, unknown>) => void;
}) {
  if (step.plugin === "delay") {
    return (
      <label>
        ms:{" "}
        <input
          type="number"
          size={6}
          min={0}
          value={Number(step.params.ms ?? 100)}
          onChange={(e) => onChange({ ms: Number(e.target.value) || 0 })}
        />
      </label>
    );
  }

  if (step.plugin === "keyboard" && step.action === "tap") {
    return (
      <KeyRecorder
        mode="tap"
        value={String(step.params.key ?? "")}
        onChange={(key) => onChange({ key })}
      />
    );
  }

  if (step.plugin === "keyboard" && step.action === "combo") {
    const keys = Array.isArray(step.params.keys) ? step.params.keys.map(String) : [];
    return (
      <KeyRecorder mode="combo" value={keys} onChange={(nextKeys) => onChange({ keys: nextKeys })} />
    );
  }

  if (step.plugin === "keyboard" && step.action === "text") {
    return (
      <input
        placeholder="text to type"
        value={String(step.params.text ?? "")}
        onChange={(e) => onChange({ text: e.target.value })}
      />
    );
  }

  if (step.plugin === "audio") {
    const target = String(step.params.target ?? "active");
    const appTargets = apps.filter((a) => a.process_name !== "*");
    const knownValues = new Set<string>([
      ...AUDIO_SPECIAL_TARGETS.map((t) => t.value),
      ...appTargets.map((a) => a.process_name),
    ]);

    return (
      <>
        <select
          value={target}
          onChange={(e) => onChange({ ...step.params, target: e.target.value })}
        >
          {AUDIO_SPECIAL_TARGETS.map((t) => (
            <option key={t.value} value={t.value}>
              {t.label}
            </option>
          ))}
          {appTargets.map((a) => (
            <option key={a.id} value={a.process_name}>
              {a.display_name} ({a.process_name})
            </option>
          ))}
          {!knownValues.has(target) && <option value={target}>{target}</option>}
        </select>

        {step.action === "change_volume" && (
          <input
            type="number"
            step="0.01"
            size={5}
            value={Number(step.params.step ?? 0.05)}
            onChange={(e) => onChange({ ...step.params, target, step: Number(e.target.value) })}
          />
        )}
        {step.action === "set_volume" && (
          <input
            type="number"
            step="0.05"
            min={0}
            max={1}
            size={5}
            value={Number(step.params.level ?? 0.5)}
            onChange={(e) => onChange({ ...step.params, target, level: Number(e.target.value) })}
          />
        )}
        {step.action === "set_mute" && (
          <label>
            <input
              type="checkbox"
              checked={Boolean(step.params.muted ?? true)}
              onChange={(e) => onChange({ ...step.params, target, muted: e.target.checked })}
            />
            muted
          </label>
        )}
      </>
    );
  }

  return null;
}
