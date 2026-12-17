import { useState } from "react";

import type {
  ActionStep,
  AppConfig,
  Automation,
  AutomationInput,
  Profile,
  TriggerType,
} from "../types/api";
import { TRIGGER_LABELS, TRIGGER_OPTIONS } from "../types/labels";
import { StepEditor } from "./StepEditor";
import { StepSummary } from "./StepSummary";

const TRIGGER_SHORT: Record<TriggerType, string> = {
  "profile:enter": "On enter",
  "profile:exit": "On exit",
  "profile:rescan": "On rescan",
};

const DEFAULT_STEPS: ActionStep[] = [
  {
    plugin: "audio",
    action: "set_mute",
    params: { target: { kind: "process", process: "discord.exe" }, muted: true },
  },
];

interface Props {
  profiles: Profile[];
  apps: AppConfig[];
  automations: Automation[];
  onCreate: (input: AutomationInput) => Promise<boolean>;
  onUpdate: (id: number, input: AutomationInput) => Promise<boolean>;
  onDelete: (id: number) => Promise<boolean>;
}

export function AutomationsPanel({
  profiles,
  apps,
  automations,
  onCreate,
  onUpdate,
  onDelete,
}: Props) {
  const [editingId, setEditingId] = useState<number | null>(null);
  const [profileId, setProfileId] = useState<string>("");
  const [trigger, setTrigger] = useState<TriggerType>("profile:enter");
  const [enabled, setEnabled] = useState<boolean>(true);
  const [steps, setSteps] = useState<ActionStep[]>(DEFAULT_STEPS);

  const resetForm = () => {
    setEditingId(null);
    setProfileId("");
    setTrigger("profile:enter");
    setEnabled(true);
    setSteps(DEFAULT_STEPS);
  };

  const startEdit = (a: Automation) => {
    setEditingId(a.id);
    setProfileId(a.profile_id ?? "");
    setTrigger(a.trigger);
    setEnabled(a.enabled);
    setSteps(a.steps);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const payload: AutomationInput = {
      profile_id: profileId || null,
      trigger,
      enabled,
      steps,
    };
    const ok =
      editingId === null ? await onCreate(payload) : await onUpdate(editingId, payload);
    if (ok) {
      resetForm();
    }
  };

  const toggleEnabled = (a: Automation) =>
    onUpdate(a.id, {
      profile_id: a.profile_id,
      trigger: a.trigger,
      enabled: !a.enabled,
      steps: a.steps,
    });

  return (
    <div className="stack">
      <section className="card card--flush">
        {automations.length === 0 ? (
          <div className="empty-state">
            No card automations yet. Run steps automatically when entering, leaving, or rescanning a
            profile.
          </div>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Profile</th>
                <th>Trigger</th>
                <th>Steps</th>
                <th>Status</th>
                <th className="th-actions">Actions</th>
              </tr>
            </thead>
            <tbody>
              {automations.map((a) => {
                const matched = a.profile_id ? profiles.find((p) => p.id === a.profile_id) : null;
                const isUnknown = Boolean(a.profile_id && !matched);
                return (
                  <tr key={a.id} className={editingId === a.id ? "is-editing" : ""}>
                    <td>
                      {a.profile_id == null ? (
                        <span className="badge">All profiles</span>
                      ) : matched ? (
                        <strong>{matched.name}</strong>
                      ) : (
                        <span className="badge badge--warn">Unknown profile</span>
                      )}
                    </td>
                    <td>
                      <span className="badge">{TRIGGER_SHORT[a.trigger]}</span>
                    </td>
                    <td>
                      <StepSummary steps={a.steps} apps={apps} />
                    </td>
                    <td>
                      <span className={`badge ${a.enabled ? "badge--ok" : ""}`}>
                        <span className={`dot ${a.enabled ? "dot--green" : ""}`} />
                        {a.enabled ? "Enabled" : "Paused"}
                      </span>
                    </td>
                    <td>
                      <div className="cell-actions">
                        <button
                          type="button"
                          className="btn btn--ghost btn--sm"
                          onClick={() => void toggleEnabled(a)}
                        >
                          {a.enabled ? "Pause" : "Enable"}
                        </button>
                        <button
                          type="button"
                          className="btn btn--ghost btn--sm"
                          disabled={isUnknown}
                          onClick={() => startEdit(a)}
                        >
                          Edit
                        </button>
                        <button
                          type="button"
                          className="btn btn--ghost btn--sm"
                          onClick={() => void onDelete(a.id)}
                        >
                          Delete
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </section>

      <section className="card">
        <div className="card-head">
          <h2 className="card-title">
            {editingId === null ? "Add automation" : "Edit automation"}
          </h2>
        </div>

        <form className="stack" onSubmit={(e) => void handleSubmit(e)}>
          <div className="form-grid">
            <label className="field">
              <span className="field-label">Profile</span>
              <select value={profileId} onChange={(e) => setProfileId(e.target.value)}>
                <option value="">All profiles</option>
                {profiles.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>

            <label className="field field--grow">
              <span className="field-label">When</span>
              <select value={trigger} onChange={(e) => setTrigger(e.target.value as TriggerType)}>
                {TRIGGER_OPTIONS.map((value) => (
                  <option key={value} value={value}>
                    {TRIGGER_LABELS[value]}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <StepEditor steps={steps} apps={apps} onChange={setSteps} />

          <div className="row">
            <button type="submit" className="btn btn--primary">
              {editingId === null ? "Add automation" : "Save automation"}
            </button>
            {editingId !== null && (
              <button type="button" className="btn btn--ghost" onClick={resetForm}>
                Cancel
              </button>
            )}
          </div>
        </form>
      </section>
    </div>
  );
}
