import type { ActionName, ActionStep, AppConfig, AudioTarget, PluginName } from "../types/api";
import { AUDIO_SPECIAL_TARGETS } from "../types/labels";
import { KeyRecorder } from "./KeyRecorder";

interface Props {
  steps: ActionStep[];
  apps: AppConfig[];
  onChange: (steps: ActionStep[]) => void;
}

const DEFAULT_AUDIO_TARGET: AudioTarget = { kind: "active" };

function targetToSelectValue(target: AudioTarget): string {
  if (target.kind === "process") return `process:${target.process}`;
  return target.kind;
}

function selectValueToTarget(value: string): AudioTarget {
  if (value === "master") return { kind: "master" };
  if (value.startsWith("process:")) return { kind: "process", process: value.slice(8) };
  return { kind: "active" };
}

const ACTIONS_BY_PLUGIN: Record<PluginName, ReadonlyArray<ActionName>> = {
  keyboard: ["tap", "combo", "text"],
  audio: ["change_volume", "set_volume", "toggle_mute", "set_mute", "play_pause", "next", "previous"],
  delay: ["sleep"],
};

function createDefaultStepForPlugin(plugin: PluginName): ActionStep {
  switch (plugin) {
    case "keyboard":
      return { plugin: "keyboard", action: "combo", params: { keys: ["ctrl", "c"] } };
    case "audio":
      return { plugin: "audio", action: "toggle_mute", params: { target: DEFAULT_AUDIO_TARGET } };
    case "delay":
      return { plugin: "delay", action: "sleep", params: { ms: 150 } };
  }
}

function createDefaultStepForAction(action: ActionName): ActionStep {
  switch (action) {
    case "tap":
      return { plugin: "keyboard", action: "tap", params: { key: "media_play_pause" } };
    case "combo":
      return { plugin: "keyboard", action: "combo", params: { keys: ["ctrl", "c"] } };
    case "text":
      return { plugin: "keyboard", action: "text", params: { text: "" } };
    case "change_volume":
      return {
        plugin: "audio",
        action: "change_volume",
        params: { target: DEFAULT_AUDIO_TARGET, step: 0.05, delta: 1 },
      };
    case "set_volume":
      return {
        plugin: "audio",
        action: "set_volume",
        params: { target: DEFAULT_AUDIO_TARGET, level: 0.5 },
      };
    case "toggle_mute":
      return { plugin: "audio", action: "toggle_mute", params: { target: DEFAULT_AUDIO_TARGET } };
    case "set_mute":
      return {
        plugin: "audio",
        action: "set_mute",
        params: { target: DEFAULT_AUDIO_TARGET, muted: true },
      };
    case "play_pause":
      return { plugin: "audio", action: "play_pause", params: { target: DEFAULT_AUDIO_TARGET } };
    case "next":
      return { plugin: "audio", action: "next", params: { target: DEFAULT_AUDIO_TARGET } };
    case "previous":
      return { plugin: "audio", action: "previous", params: { target: DEFAULT_AUDIO_TARGET } };
    case "sleep":
      return { plugin: "delay", action: "sleep", params: { ms: 150 } };
  }
}

export function StepEditor({ steps, apps, onChange }: Props) {
  const replaceStep = (idx: number, nextStep: ActionStep) => {
    onChange(steps.map((s, i) => (i === idx ? nextStep : s)));
  };

  const removeStep = (idx: number) => {
    if (steps.length <= 1) return;
    onChange(steps.filter((_, i) => i !== idx));
  };

  const addStep = () => {
    onChange([...steps, createDefaultStepForAction("tap")]);
  };

  return (
    <div>
      {steps.map((step, idx) => (
        <div className="row" key={idx}>
          <span>#{idx + 1}</span>
          <select
            value={step.plugin}
            onChange={(e) => replaceStep(idx, createDefaultStepForPlugin(e.target.value as PluginName))}
          >
            <option value="keyboard">keyboard</option>
            <option value="audio">audio</option>
            <option value="delay">delay</option>
          </select>

          <select
            value={step.action}
            onChange={(e) => replaceStep(idx, createDefaultStepForAction(e.target.value as ActionName))}
          >
            {ACTIONS_BY_PLUGIN[step.plugin].map((act) => (
              <option key={act} value={act}>
                {act}
              </option>
            ))}
          </select>

          <StepParamsInput step={step} apps={apps} onChange={(next) => replaceStep(idx, next)} />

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
  onChange: (nextStep: ActionStep) => void;
}) {
  if (step.plugin === "delay") {
    return (
      <label>
        ms:{" "}
        <input
          type="number"
          size={6}
          min={0}
          value={step.params?.ms ?? 0}
          onChange={(e) =>
            onChange({ ...step, params: { ms: Math.max(0, Number(e.target.value) || 0) } })
          }
        />
      </label>
    );
  }

  if (step.plugin === "keyboard") {
    switch (step.action) {
      case "tap":
        return (
          <KeyRecorder
            mode="tap"
            value={step.params.key}
            onChange={(key) => onChange({ ...step, params: { key } })}
          />
        );
      case "combo":
        return (
          <KeyRecorder
            mode="combo"
            value={step.params.keys}
            onChange={(keys) => onChange({ ...step, params: { keys } })}
          />
        );
      case "text":
        return (
          <input
            placeholder="text to type"
            value={step.params.text}
            onChange={(e) => onChange({ ...step, params: { text: e.target.value } })}
          />
        );
    }
  }

  const currentTarget = step.params?.target ?? DEFAULT_AUDIO_TARGET;
  const targetVal = targetToSelectValue(currentTarget);
  const appTargets = apps.filter((a) => a.process_name !== "*");
  const knownValues = new Set<string>([
    ...AUDIO_SPECIAL_TARGETS.map((t) => t.value),
    ...appTargets.map((a) => `process:${a.process_name}`),
  ]);

  const updateTarget = (nextTarget: AudioTarget) => {
    switch (step.action) {
      case "change_volume":
        onChange({
          ...step,
          params: {
            step: step.params?.step ?? 0.05,
            delta: step.params?.delta ?? 1,
            target: nextTarget,
          },
        });
        return;
      case "set_volume":
        onChange({ ...step, params: { ...step.params, target: nextTarget } });
        return;
      case "set_mute":
        onChange({ ...step, params: { ...step.params, target: nextTarget } });
        return;
      case "toggle_mute":
      case "play_pause":
      case "next":
      case "previous":
        onChange({ ...step, params: { target: nextTarget } });
        return;
    }
  };

  return (
    <>
      <select value={targetVal} onChange={(e) => updateTarget(selectValueToTarget(e.target.value))}>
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
            {currentTarget.kind === "process" ? currentTarget.process : targetVal}
          </option>
        )}
      </select>

      {step.action === "change_volume" && (
        <input
          type="number"
          step="0.01"
          min={0.01}
          max={1}
          size={5}
          value={step.params?.step ?? 0.05}
          onChange={(e) =>
            onChange({
              ...step,
              params: {
                target: currentTarget,
                delta: step.params?.delta ?? 1,
                step: Number(e.target.value),
              },
            })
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
          value={step.params.level}
          onChange={(e) =>
            onChange({
              ...step,
              params: { ...step.params, level: Number(e.target.value) },
            })
          }
        />
      )}
      {step.action === "set_mute" && (
        <label>
          <input
            type="checkbox"
            checked={step.params.muted}
            onChange={(e) =>
              onChange({
                ...step,
                params: { ...step.params, muted: e.target.checked },
              })
            }
          />
          muted
        </label>
      )}
    </>
  );
}
