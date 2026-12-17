import type { ActionStep, AppConfig } from "../types/api";
import { formatStep } from "../types/formatStep";
import "./StepEditor.css";

interface Props {
  steps: ActionStep[];
  apps: AppConfig[];
}

/** Renders a sequence of macro steps as compact, readable chips instead of raw JSON. */
export function StepSummary({ steps, apps }: Props) {
  return (
    <div className="step-chain">
      {steps.map((step, idx) => (
        <span className="step-chain-item" key={idx}>
          {idx > 0 && <span className="step-arrow">→</span>}
          <span className={`step-chip step-chip--${step.plugin}`}>{formatStep(step, apps)}</span>
        </span>
      ))}
    </div>
  );
}
