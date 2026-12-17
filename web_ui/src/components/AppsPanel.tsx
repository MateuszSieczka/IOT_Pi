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
  const canUseActive = Boolean(activeProcess && activeProcess !== GLOBAL_PROCESS && !editsGlobal);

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
    <div className="stack">
      <section className="card card--flush">
        <table className="data-table">
          <thead>
            <tr>
              <th>Application</th>
              <th>Process</th>
              <th>Mappings</th>
              <th className="th-actions">Actions</th>
            </tr>
          </thead>
          <tbody>
            {apps.map((a) => {
              const count = mappings.filter((m) => m.app_id === a.id).length;
              const isGlobal = a.process_name === GLOBAL_PROCESS;
              return (
                <tr key={a.id} className={editingId === a.id ? "is-editing" : ""}>
                  <td>
                    <span className="row">
                      <strong>{a.display_name}</strong>
                      {isGlobal && <span className="badge">Fallback</span>}
                    </span>
                  </td>
                  <td>
                    <span className="code-pill">{a.process_name}</span>
                  </td>
                  <td className="muted">{count > 0 ? count : "—"}</td>
                  <td>
                    <div className="cell-actions">
                      <button
                        type="button"
                        className="btn btn--ghost btn--sm"
                        onClick={() => startEdit(a)}
                      >
                        Edit
                      </button>
                      <DeleteButton
                        alsoDeletes={describeCounts({ mapping: count })}
                        disabled={isGlobal}
                        onDelete={() => onDelete(a.id)}
                      />
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>

      <section className="card">
        <div className="card-head">
          <h2 className="card-title">{editingId === null ? "Add application" : "Edit application"}</h2>
        </div>

        <form className="form-grid" onSubmit={(e) => void handleSubmit(e)}>
          <label className="field field--grow">
            <span className="field-label">Process name</span>
            <input
              required
              className="mono"
              disabled={editsGlobal}
              placeholder="e.g. code.exe"
              value={processName}
              onChange={(e) => setProcessName(e.target.value)}
            />
          </label>

          <label className="field field--grow">
            <span className="field-label">Display name</span>
            <input
              required
              placeholder="e.g. VS Code"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
            />
          </label>

          <button
            type="button"
            className="btn"
            disabled={!canUseActive}
            onClick={() => activeProcess && setProcessName(activeProcess)}
          >
            {canUseActive ? `Use ${activeProcess}` : "Use active window"}
          </button>

          <button type="submit" className="btn btn--primary">
            {editingId === null ? "Add" : "Save"}
          </button>

          {editingId !== null && (
            <button type="button" className="btn btn--ghost" onClick={reset}>
              Cancel
            </button>
          )}
        </form>
      </section>
    </div>
  );
}
