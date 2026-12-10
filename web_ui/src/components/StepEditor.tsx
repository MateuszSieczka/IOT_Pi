import {
  AUDIO_SPECIAL_TARGETS,
  type ActionName,
  type ActionStep,
  type AppConfig,
  type AudioTarget,
  type PluginName,
} from "../types/api";
import { KeyRecorder } from "./KeyRecorder";

interface Props {
  steps: ActionStep[];
  apps: AppConfig[];
  onChange: (steps: ActionStep[]) => void;
}

const DEFAULT_AUDIO_TARGET: AudioTarget = { kind: "active" };

function targetToSelectValue(raw: unknown): string {
  if (typeof raw === "object" && raw !== null && "kind" in raw) {
    const t = raw as AudioTarget;
    if (t.kind === "process") return `process:${t.process}`;
    if (t.kind === "master") return "master";
  }
  return "active";
}

function selectValueToTarget(value: string): AudioTarget {
  if (value === "master") return { kind: "master" };
  if (value.startsWith("process:")) return { kind: "process", process: value.slice(8) };
  return { kind: "active" };
}

const DEFAULT_ACTIONS: Record<PluginName, { action: ActionName; params: Record<string, unknown> }> = {
  keyboard: { action: "combo", params: { keys: ["ctrl", "c"] } },
  audio: { action: "toggle_mute", params: { target: DEFAULT_AUDIO_TARGET } },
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
  change_volume: { target: DEFAULT_AUDIO_TARGET, step: 0.05 },
  set_volume: { target: DEFAULT_AUDIO_TARGET, level: 0.5 },
  toggle_mute: { target: DEFAULT_AUDIO_TARGET },
  set_mute: { target: DEFAULT_AUDIO_TARGET, muted: true },
  play_pause: { target: DEFAULT_AUDIO_TARGET },
  next: { target: DEFAULT_AUDIO_TARGET },
  previous: { target: DEFAULT_AUDIO_TARGET },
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
    const targetVal = targetToSelectValue(step.params.target);
    const targetObj = selectValueToTarget(targetVal);
    const appTargets = apps.filter((a) => a.process_name !== "*");
    const knownValues = new Set<string>([
      ...AUDIO_SPECIAL_TARGETS.map((t) => t.value),
      ...appTargets.map((a) => `process:${a.process_name}`),
    ]);

    return (
      <>
        <select
          value={targetVal}
          onChange={(e) => onChange({ ...step.params, target: selectValueToTarget(e.target.value) })}
        >
          {AUDIO_SPECIAL_TARGETS.map((t) => (
            <option key={t.value} value={t.value}>
              {t.label}
            </option>
          ))}
          {appTargets.map((a) => (
            <option key={a.id} value={`process:${a.process_name}`}>
              {a.display_name} ({a.process_name})
            </option>
          ))}
          {!knownValues.has(targetVal) && (
            <option value={targetVal}>
              {targetObj.kind === "process" ? targetObj.process : targetVal}
            </option>
          )}
        </select>

        {step.action === "change_volume" && (
          <input
            type="number"
            step="0.01"
            size={5}
            value={Number(step.params.step ?? 0.05)}
            onChange={(e) =>
              onChange({ ...step.params, target: targetObj, step: Number(e.target.value) })
            }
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
            onChange={(e) =>
              onChange({ ...step.params, target: targetObj, level: Number(e.target.value) })
            }
          />
        )}
        {step.action === "set_mute" && (
          <label>
            <input
              type="checkbox"
              checked={Boolean(step.params.muted ?? true)}
              onChange={(e) =>
                onChange({ ...step.params, target: targetObj, muted: e.target.checked })
              }
            />
            muted
          </label>
        )}
      </>
    );
  }

  return null;
}
