import type { ActionStep, AppConfig, AudioTarget, PluginName } from "../types/api";
import { ACTION_LABELS, AUDIO_SPECIAL_TARGETS, PLUGIN_LABELS } from "../types/labels";
import {
  DEFAULT_AUDIO_TARGET,
  STEP_TEMPLATES,
  type StepOf,
  templatesOf,
} from "../types/stepTemplates";
import { PlusIcon } from "./Icons";
import { KeyRecorder } from "./KeyRecorder";
import "./StepEditor.css";

interface Props {
  steps: ActionStep[];
  apps: AppConfig[];
  onChange: (steps: ActionStep[]) => void;
}

function targetToSelectValue(target: AudioTarget): string {
  if (target.kind === "process") return `process:${target.process}`;
  return target.kind;
}

function selectValueToTarget(value: string): AudioTarget {
  if (value === "master") return { kind: "master" };
  if (value.startsWith("process:")) return { kind: "process", process: value.slice(8) };
  return { kind: "active" };
}

function clampPercent(raw: number, min: number, max: number): number {
  const clamped = Math.min(max, Math.max(min, Math.round(raw) || min));
  return clamped / 100;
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
    onChange([...steps, STEP_TEMPLATES.keyboard.tap]);
  };

  return (
    <div className="step-editor">
      {steps.map((step, idx) => (
        <div className="step-row" key={idx}>
          <span className="step-index">{idx + 1}.</span>
          <select
            value={step.plugin}
            onChange={(e) => replaceStep(idx, templatesOf(e.target.value as PluginName)[0])}
          >
            {(Object.keys(STEP_TEMPLATES) as PluginName[]).map((plugin) => (
              <option key={plugin} value={plugin}>
                {PLUGIN_LABELS[plugin]}
              </option>
            ))}
          </select>

          <select
            value={step.action}
            onChange={(e) => replaceStep(idx, templatesOf(step.plugin)[e.target.selectedIndex])}
          >
            {templatesOf(step.plugin).map(({ action }) => (
              <option key={action} value={action}>
                {ACTION_LABELS[action]}
              </option>
            ))}
          </select>

          <StepParamsInput step={step} apps={apps} onChange={(next) => replaceStep(idx, next)} />

          <button
            type="button"
            className="btn btn--ghost btn--sm step-remove"
            title="Remove step"
            onClick={() => removeStep(idx)}
            disabled={steps.length <= 1}
          >
            ×
          </button>
        </div>
      ))}
      <div>
        <button type="button" className="btn btn--sm" onClick={addStep}>
          <PlusIcon />
          Add step
        </button>
      </div>
    </div>
  );
}

interface ParamsProps<Step extends ActionStep> {
  step: Step;
  onChange: (nextStep: ActionStep) => void;
}

function StepParamsInput({
  step,
  apps,
  onChange,
}: ParamsProps<ActionStep> & { apps: AppConfig[] }) {
  switch (step.plugin) {
    case "keyboard":
      return <KeyboardParamsInput step={step} onChange={onChange} />;
    case "audio":
      return <AudioParamsInput step={step} apps={apps} onChange={onChange} />;
    case "delay":
      return <DelayParamsInput step={step} onChange={onChange} />;
  }
}

function DelayParamsInput({ step, onChange }: ParamsProps<StepOf<"delay">>) {
  return (
    <label className="row">
      <input
        type="number"
        size={6}
        min={0}
        step={50}
        value={step.params?.ms ?? 0}
        onChange={(e) =>
          onChange({ ...step, params: { ms: Math.max(0, Number(e.target.value) || 0) } })
        }
      />
      <span className="muted">ms</span>
    </label>
  );
}

function KeyboardParamsInput({ step, onChange }: ParamsProps<StepOf<"keyboard">>) {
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
          placeholder="Text to type"
          value={step.params.text}
          onChange={(e) => onChange({ ...step, params: { text: e.target.value } })}
        />
      );
  }
}

function AudioParamsInput({
  step,
  apps,
  onChange,
}: ParamsProps<StepOf<"audio">> & { apps: AppConfig[] }) {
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
        <label className="row">
          <input
            type="number"
            min={1}
            max={100}
            step={1}
            size={4}
            value={Math.round((step.params?.step ?? 0.05) * 100)}
            onChange={(e) =>
              onChange({
                ...step,
                params: {
                  target: currentTarget,
                  delta: step.params?.delta ?? 1,
                  step: clampPercent(Number(e.target.value), 1, 100),
                },
              })
            }
          />
          <span className="muted">%</span>
        </label>
      )}
      {step.action === "set_volume" && (
        <label className="row">
          <input
            type="number"
            min={0}
            max={100}
            step={5}
            size={4}
            value={Math.round(step.params.level * 100)}
            onChange={(e) =>
              onChange({
                ...step,
                params: { ...step.params, level: clampPercent(Number(e.target.value), 0, 100) },
              })
            }
          />
          <span className="muted">%</span>
        </label>
      )}
      {step.action === "set_mute" && (
        <label className="checkbox-label">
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
          Muted
        </label>
      )}
    </>
  );
}
