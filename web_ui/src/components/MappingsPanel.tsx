import { useEffect, useState } from "react";

import type {
  ActionStep,
  AppConfig,
  ControlType,
  GestureType,
  Mapping,
  MappingInput,
  Profile,
} from "../types/api";
import { StepEditor } from "./StepEditor";

interface Props {
  profiles: Profile[];
  apps: AppConfig[];
  mappings: Mapping[];
  onCreate: (input: MappingInput) => Promise<boolean>;
  onUpdate: (id: number, input: MappingInput) => Promise<boolean>;
  onDelete: (id: number) => Promise<boolean>;
}

const GESTURES_BY_CONTROL: Record<ControlType, GestureType[]> = {
  green: ["short", "long", "double"],
  red: ["short", "double"],
  encoder: ["rotate", "rotate_cw", "rotate_ccw"],
};

export function MappingsPanel({ profiles, apps, mappings, onCreate, onUpdate, onDelete }: Props) {
  const [profileId, setProfileId] = useState<number>(profiles[0]?.id ?? 1);
  const [appId, setAppId] = useState<number>(apps[0]?.id ?? 1);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [control, setControl] = useState<ControlType>("green");
  const [gesture, setGesture] = useState<GestureType>("short");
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

  const handleControlChange = (next: ControlType) => {
    setControl(next);
    setGesture(GESTURES_BY_CONTROL[next][0]);
  };

  const resetForm = () => {
    setEditingId(null);
    setLabel("");
    setSteps([{ plugin: "keyboard", action: "combo", params: { keys: ["ctrl", "c"] } }]);
  };

  const startEdit = (m: Mapping) => {
    setEditingId(m.id);
    setProfileId(m.profile_id);
    setAppId(m.app_id);
    setControl(m.control);
    setGesture(m.gesture);
    setLabel(m.label);
    setSteps(m.steps);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const payload: MappingInput = {
      profile_id: profileId,
      app_id: appId,
      control,
      gesture,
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
          <select value={profileId} onChange={(e) => setProfileId(Number(e.target.value))}>
            {profiles.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          App:{" "}
          <select value={appId} onChange={(e) => setAppId(Number(e.target.value))}>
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
          <select
            value={control}
            onChange={(e) => handleControlChange(e.target.value as ControlType)}
          >
            <option value="green">green</option>
            <option value="red">red</option>
            <option value="encoder">encoder</option>
          </select>
          <select value={gesture} onChange={(e) => setGesture(e.target.value as GestureType)}>
            {GESTURES_BY_CONTROL[control].map((g) => (
              <option key={g} value={g}>
                {g}
              </option>
            ))}
          </select>
          <input
            placeholder="OLED hint label"
            value={label}
            onChange={(e) => setLabel(e.target.value)}
            maxLength={32}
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
            <th>Control</th>
            <th>Gesture</th>
            <th>Label</th>
            <th>Steps</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {filtered.map((m) => (
            <tr key={m.id}>
              <td>{m.control}</td>
              <td>{m.gesture}</td>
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
              <td colSpan={5}>No mappings for this profile/app (inherits '*' fallback).</td>
            </tr>
          )}
        </tbody>
      </table>
    </section>
  );
}
