import { useState } from "react";

import type { AppConfig, AppInput } from "../types/api";

interface Props {
  apps: AppConfig[];
  activeProcess: string | null;
  onCreate: (input: AppInput) => Promise<boolean>;
  onDelete: (id: number) => Promise<boolean>;
}

export function AppsPanel({ apps, activeProcess, onCreate, onDelete }: Props) {
  const [processName, setProcessName] = useState("");
  const [displayName, setDisplayName] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const ok = await onCreate({
      process_name: processName.trim().toLowerCase(),
      display_name: displayName.trim(),
    });
    if (ok) {
      setProcessName("");
      setDisplayName("");
    }
  };

  return (
    <section>
      <h2>Applications</h2>
      <form className="row" onSubmit={(e) => void handleSubmit(e)}>
        <input
          required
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
          disabled={!activeProcess || activeProcess === "*"}
          onClick={() => activeProcess && setProcessName(activeProcess)}
        >
          Use active process
        </button>
        <button type="submit">Add</button>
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
                <button
                  type="button"
                  disabled={a.process_name === "*"}
                  onClick={() => void onDelete(a.id)}
                >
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
