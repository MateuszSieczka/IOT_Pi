import { useState } from "react";

import type { AppConfig, AppInput, Mapping } from "../types/api";
import { DeleteButton, describeCounts } from "./DeleteButton";

/** Stands for every app without its own mappings. */
const GLOBAL_PROCESS = "*";

interface Props {
  apps: AppConfig[];
  mappings: Mapping[];
  activeProcess: string | null;
  onCreate: (input: AppInput) => Promise<boolean>;
  onUpdate: (id: number, input: AppInput) => Promise<boolean>;
  onDelete: (id: number) => Promise<boolean>;
}

export function AppsPanel({ apps, mappings, activeProcess, onCreate, onUpdate, onDelete }: Props) {
  const [editingId, setEditingId] = useState<number | null>(null);
  const [processName, setProcessName] = useState("");
  const [displayName, setDisplayName] = useState("");

  const reset = () => {
    setEditingId(null);
    setProcessName("");
    setDisplayName("");
  };

  const startEdit = (a: AppConfig) => {
    setEditingId(a.id);
    setProcessName(a.process_name);
    setDisplayName(a.display_name);
  };

  const editsGlobal = apps.some((a) => a.id === editingId && a.process_name === GLOBAL_PROCESS);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const payload: AppInput = {
      process_name: processName.trim().toLowerCase(),
      display_name: displayName.trim(),
    };
    const ok =
      editingId === null ? await onCreate(payload) : await onUpdate(editingId, payload);
    if (ok) {
      reset();
    }
  };

  return (
    <section>
      <h2>Applications</h2>
      <form className="row" onSubmit={(e) => void handleSubmit(e)}>
        <input
          required
          disabled={editsGlobal}
          placeholder="process_name (e.g. code.exe)"
          value={processName}
          onChange={(e) => setProcessName(e.target.value)}
        />
        <input
          required
          placeholder="Display name (e.g. VS Code)"
          value={displayName}
          onChange={(e) => setDisplayName(e.target.value)}
        />
        <button
          type="button"
          disabled={!activeProcess || activeProcess === GLOBAL_PROCESS || editsGlobal}
          onClick={() => activeProcess && setProcessName(activeProcess)}
        >
          Use active process
        </button>
        <button type="submit">{editingId === null ? "Add" : "Save"}</button>
        {editingId !== null && (
          <button type="button" onClick={reset}>
            Cancel
          </button>
        )}
      </form>

      <table>
        <thead>
          <tr>
            <th>ID</th>
            <th>Process</th>
            <th>Display Name</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {apps.map((a) => (
            <tr key={a.id}>
              <td>{a.id}</td>
              <td>
                <code>{a.process_name}</code>
              </td>
              <td>{a.display_name}</td>
              <td>
                <button type="button" onClick={() => startEdit(a)}>
                  Edit
                </button>{" "}
                <DeleteButton
                  alsoDeletes={describeCounts({
                    mapping: mappings.filter((m) => m.app_id === a.id).length,
                  })}
                  disabled={a.process_name === GLOBAL_PROCESS}
                  onDelete={() => onDelete(a.id)}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
