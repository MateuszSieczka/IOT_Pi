import { useState } from "react";

import {
  TRIGGER_OPTIONS,
  type ActionStep,
  type AppConfig,
  type Automation,
  type AutomationInput,
  type Profile,
  type TriggerType,
} from "../types/api";
import { StepEditor } from "./StepEditor";

interface Props {
  profiles: Profile[];
  apps: AppConfig[];
  automations: Automation[];
  onCreate: (input: AutomationInput) => Promise<boolean>;
  onUpdate: (id: number, input: AutomationInput) => Promise<boolean>;
  onDelete: (id: number) => Promise<boolean>;
}

const TRIGGER_LABELS: Record<TriggerType, string> = Object.fromEntries(
  TRIGGER_OPTIONS.map((opt) => [opt.value, opt.label]),
) as Record<TriggerType, string>;

export function AutomationsPanel({
  profiles,
  apps,
  automations,
  onCreate,
  onUpdate,
  onDelete,
}: Props) {
  const [profileId, setProfileId] = useState<string>("");
  const [trigger, setTrigger] = useState<TriggerType>("profile:enter");
  const [steps, setSteps] = useState<ActionStep[]>([
    {
      plugin: "audio",
      action: "set_mute",
      params: { target: { kind: "process", process: "discord.exe" }, muted: true },
    },
  ]);

  const profileName = (id: number | null) =>
    id === null ? "All" : (profiles.find((p) => p.id === id)?.name ?? `#${id}`);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    await onCreate({
      profile_id: profileId ? Number(profileId) : null,
      trigger,
      enabled: true,
      steps,
    });
  };

  const toggleEnabled = (a: Automation) =>
    onUpdate(a.id, {
      profile_id: a.profile_id,
      trigger: a.trigger,
      enabled: !a.enabled,
      steps: a.steps,
    });

  return (
    <section>
      <h2>Automations</h2>
      <form className="box" onSubmit={(e) => void handleSubmit(e)}>
        <div className="row">
          <select value={profileId} onChange={(e) => setProfileId(e.target.value)}>
            <option value="">All profiles</option>
            {profiles.map((p) => (
              <option key={p.id} value={String(p.id)}>
                {p.name}
              </option>
            ))}
          </select>
          <select value={trigger} onChange={(e) => setTrigger(e.target.value as TriggerType)}>
            {TRIGGER_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
          <button type="submit">Add automation</button>
        </div>
        <StepEditor steps={steps} apps={apps} onChange={setSteps} />
      </form>

      <table>
        <thead>
          <tr>
            <th>ID</th>
            <th>Profile</th>
            <th>Trigger</th>
            <th>Enabled</th>
            <th>Steps</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {automations.map((a) => (
            <tr key={a.id}>
              <td>{a.id}</td>
              <td>{profileName(a.profile_id)}</td>
              <td>{TRIGGER_LABELS[a.trigger] ?? a.trigger}</td>
              <td>{a.enabled ? "yes" : "no"}</td>
              <td>
                <code>{JSON.stringify(a.steps)}</code>
              </td>
              <td>
                <button type="button" onClick={() => void toggleEnabled(a)}>
                  {a.enabled ? "Disable" : "Enable"}
                </button>{" "}
                <button type="button" onClick={() => void onDelete(a.id)}>
                  Delete
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
