import { useState } from "react";

import type { Automation, Mapping, Profile, ProfileInput } from "../types/api";
import { DeleteButton, describeCounts } from "./DeleteButton";

interface Props {
  profiles: Profile[];
  mappings: Mapping[];
  automations: Automation[];
  lastRfidUid: string | null;
  onCreate: (input: ProfileInput) => Promise<boolean>;
  onUpdate: (id: number, input: ProfileInput) => Promise<boolean>;
  onDelete: (id: number) => Promise<boolean>;
}

export function ProfilesPanel({
  profiles,
  mappings,
  automations,
  lastRfidUid,
  onCreate,
  onUpdate,
  onDelete,
}: Props) {
  const [editingId, setEditingId] = useState<number | null>(null);
  const [name, setName] = useState("");
  const [rfidUid, setRfidUid] = useState("");
  const [isDefault, setIsDefault] = useState(false);

  const reset = () => {
    setEditingId(null);
    setName("");
    setRfidUid("");
    setIsDefault(false);
  };

  const startEdit = (p: Profile) => {
    setEditingId(p.id);
    setName(p.name);
    setRfidUid(p.rfid_uid ?? "");
    setIsDefault(p.is_default);
  };

  const editingProfile = editingId === null ? null : (profiles.find((p) => p.id === editingId) ?? null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const payload: ProfileInput = {
      name: name.trim(),
      rfid_uid: rfidUid.trim() || null,
      is_default: isDefault,
    };
    const ok =
      editingId === null ? await onCreate(payload) : await onUpdate(editingId, payload);
    if (ok) {
      reset();
    }
  };

  return (
    <section>
      <h2>Profiles & RFID</h2>
      <form className="row" onSubmit={(e) => void handleSubmit(e)}>
        <input
          required
          placeholder="Profile name"
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <input
          placeholder="RFID UID (optional)"
          value={rfidUid}
          onChange={(e) => setRfidUid(e.target.value)}
        />
        <button
          type="button"
          disabled={!lastRfidUid}
          onClick={() => lastRfidUid && setRfidUid(lastRfidUid)}
        >
          Use last RFID
        </button>
        <label title={editingProfile?.is_default ? "Set another profile as default to change" : undefined}>
          <input
            type="checkbox"
            checked={isDefault}
            disabled={editingProfile?.is_default === true}
            onChange={(e) => setIsDefault(e.target.checked)}
          />
          Default
        </label>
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
            <th>Name</th>
            <th>RFID UID</th>
            <th>Default</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {profiles.map((p) => (
            <tr key={p.id}>
              <td>{p.id}</td>
              <td>{p.name}</td>
              <td>
                <code>{p.rfid_uid ?? "-"}</code>
              </td>
              <td>{p.is_default ? "yes" : ""}</td>
              <td>
                <button type="button" onClick={() => startEdit(p)}>
                  Edit
                </button>{" "}
                <DeleteButton
                  alsoDeletes={describeCounts({
                    mapping: mappings.filter((m) => m.profile_id === p.id).length,
                    automation: automations.filter((a) => a.profile_id === p.id).length,
                  })}
                  onDelete={() => onDelete(p.id)}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
