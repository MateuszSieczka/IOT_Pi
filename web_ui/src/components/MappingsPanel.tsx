import { useEffect, useState } from "react";

import type {
  ActionStep,
  AppConfig,
  Mapping,
  MappingInput,
  MappingSlot,
  Profile,
} from "../types/api";
import { MAPPING_SLOT_GROUPS, MAPPING_SLOT_LABELS } from "../types/labels";
import { StepEditor } from "./StepEditor";
import { StepSummary } from "./StepSummary";

interface Props {
  profiles: Profile[];
  apps: AppConfig[];
  mappings: Mapping[];
  onCreate: (input: MappingInput) => Promise<boolean>;
  onUpdate: (id: number, input: MappingInput) => Promise<boolean>;
  onDelete: (id: number) => Promise<boolean>;
}

function slotDotClass(slot: MappingSlot): string {
  if (slot.startsWith("green:")) return "dot--green";
  if (slot.startsWith("red:")) return "dot--red";
  return "";
}

export function MappingsPanel({ profiles, apps, mappings, onCreate, onUpdate, onDelete }: Props) {
  const [profileId, setProfileId] = useState<string>(profiles[0].id);
  const [appId, setAppId] = useState<number>(apps[0]?.id ?? 1);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [slot, setSlot] = useState<MappingSlot>("green:short");
  const [label, setLabel] = useState("");
  const [steps, setSteps] = useState<ActionStep[]>([
    { plugin: "keyboard", action: "combo", params: { keys: ["ctrl", "c"] } },
  ]);

  useEffect(() => {
    if (!profiles.some((p) => p.id === profileId)) {
      setProfileId(profiles[0].id);
    }
  }, [profiles, profileId]);

  useEffect(() => {
    if (apps.length && !apps.some((a) => a.id === appId)) {
      setAppId(apps[0].id);
    }
  }, [apps, appId]);

  const resetForm = () => {
    setEditingId(null);
    setLabel("");
    setSteps([{ plugin: "keyboard", action: "combo", params: { keys: ["ctrl", "c"] } }]);
  };

  /** A mapping being edited belongs to the profile and app on the screen, so it stays with them. */
  const showOther = (change: () => void) => {
    if (editingId !== null) resetForm();
    change();
  };

  const startEdit = (m: Mapping) => {
    setEditingId(m.id);
    setProfileId(m.profile_id);
    setAppId(m.app_id);
    setSlot(m.slot);
    setLabel(m.label);
    setSteps(m.steps);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const payload: MappingInput = {
      profile_id: profileId,
      app_id: appId,
      slot,
      label: label.trim(),
      steps,
    };
    const ok =
      editingId === null ? await onCreate(payload) : await onUpdate(editingId, payload);
    if (ok) {
      resetForm();
    }
  };

  const filtered = mappings.filter((m) => m.profile_id === profileId && m.app_id === appId);

  return (
    <div className="stack">
      <div className="filter-bar">
        <label className="field">
          <span className="field-label">Profile</span>
          <select
            value={profileId}
            onChange={(e) => showOther(() => setProfileId(e.target.value))}
          >
            {profiles.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>

        <label className="field">
          <span className="field-label">Application</span>
          <select
            value={appId}
            onChange={(e) => showOther(() => setAppId(Number(e.target.value)))}
          >
            {apps.map((a) => (
              <option key={a.id} value={a.id}>
                {a.display_name} ({a.process_name})
              </option>
            ))}
          </select>
        </label>
      </div>

      <section className="card card--flush">
        {filtered.length === 0 ? (
          <div className="empty-state">
            No mappings for this profile and app — inherits from Desktop (<code>*</code>).
          </div>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Input</th>
                <th>OLED hint</th>
                <th>Steps</th>
                <th className="th-actions">Actions</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((m) => (
                <tr key={m.id} className={editingId === m.id ? "is-editing" : ""}>
                  <td>
                    <span className="slot-cell">
                      <span className={`dot ${slotDotClass(m.slot)}`} />
                      {MAPPING_SLOT_LABELS[m.slot]}
                    </span>
                  </td>
                  <td>
                    {m.label ? <span className="code-pill">{m.label}</span> : <span className="subtle">—</span>}
                  </td>
                  <td>
                    <StepSummary steps={m.steps} apps={apps} />
                  </td>
                  <td>
                    <div className="cell-actions">
                      <button
                        type="button"
                        className="btn btn--ghost btn--sm"
                        onClick={() => startEdit(m)}
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="btn btn--ghost btn--sm"
                        onClick={() => void onDelete(m.id)}
                      >
                        Delete
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section className="card">
        <div className="card-head">
          <h2 className="card-title">{editingId === null ? "Add mapping" : "Edit mapping"}</h2>
        </div>

        <form className="stack" onSubmit={(e) => void handleSubmit(e)}>
          <div className="form-grid">
            <label className="field">
              <span className="field-label">Input slot</span>
              <select value={slot} onChange={(e) => setSlot(e.target.value as MappingSlot)}>
                {MAPPING_SLOT_GROUPS.map((group) => (
                  <optgroup key={group.label} label={group.label}>
                    {group.slots.map((slotVal) => (
                      <option key={slotVal} value={slotVal}>
                        {MAPPING_SLOT_LABELS[slotVal]}
                      </option>
                    ))}
                  </optgroup>
                ))}
              </select>
            </label>

            <label className="field field--grow">
              <span className="field-label">OLED hint label</span>
              <input
                placeholder="Short label on Gizmo screen (e.g. Play, Mute)"
                value={label}
                onChange={(e) => setLabel(e.target.value)}
              />
            </label>
          </div>

          <StepEditor steps={steps} apps={apps} onChange={setSteps} />

          <div className="row">
            <button type="submit" className="btn btn--primary">
              {editingId === null ? "Add mapping" : "Save mapping"}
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
