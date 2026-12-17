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

interface Props {
  profiles: Profile[];
  apps: AppConfig[];
  mappings: Mapping[];
  onCreate: (input: MappingInput) => Promise<boolean>;
  onUpdate: (id: number, input: MappingInput) => Promise<boolean>;
  onDelete: (id: number) => Promise<boolean>;
}

export function MappingsPanel({ profiles, apps, mappings, onCreate, onUpdate, onDelete }: Props) {
  const [profileId, setProfileId] = useState<number>(profiles[0]?.id ?? 1);
  const [appId, setAppId] = useState<number>(apps[0]?.id ?? 1);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [slot, setSlot] = useState<MappingSlot>("green:short");
  const [label, setLabel] = useState("");
  const [steps, setSteps] = useState<ActionStep[]>([
    { plugin: "keyboard", action: "combo", params: { keys: ["ctrl", "c"] } },
  ]);

  useEffect(() => {
    if (profiles.length && !profiles.some((p) => p.id === profileId)) {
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
    <section>
      <h2>Mappings & Macros</h2>
      <div className="row">
        <label>
          Profile:{" "}
          <select
            value={profileId}
            onChange={(e) => showOther(() => setProfileId(Number(e.target.value)))}
          >
            {profiles.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          App:{" "}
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

      <form className="box" onSubmit={(e) => void handleSubmit(e)}>
        <div className="row">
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
          <input
            placeholder="OLED hint label"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
          />
          <button type="submit">{editingId === null ? "Add mapping" : "Save mapping"}</button>
          {editingId !== null && (
            <button type="button" onClick={resetForm}>
              Cancel
            </button>
          )}
        </div>
        <StepEditor steps={steps} apps={apps} onChange={setSteps} />
      </form>

      <table>
        <thead>
          <tr>
            <th>Slot</th>
            <th>Label</th>
            <th>Steps</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {filtered.map((m) => (
            <tr key={m.id}>
              <td>{MAPPING_SLOT_LABELS[m.slot]}</td>
              <td>{m.label}</td>
              <td>
                <code>{JSON.stringify(m.steps)}</code>
              </td>
              <td>
                <button type="button" onClick={() => startEdit(m)}>
                  Edit
                </button>{" "}
                <button type="button" onClick={() => void onDelete(m.id)}>
                  Delete
                </button>
              </td>
            </tr>
          ))}
          {filtered.length === 0 && (
            <tr>
              <td colSpan={4}>No mappings for this profile/app (inherits '*' fallback).</td>
            </tr>
          )}
        </tbody>
      </table>
    </section>
  );
}
