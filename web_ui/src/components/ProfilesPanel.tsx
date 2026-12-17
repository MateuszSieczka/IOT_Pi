import { useState } from "react";

import type { Automation, Mapping, ProfileInput, Profiles } from "../types/api";
import { DeleteButton, describeCounts } from "./DeleteButton";

/** Every Gizmo has this profile and goes back to it when the active one is deleted. */
const DEFAULT_PROFILE_ID = "97794510-20a5-4d6d-af43-f883a6479073";

interface Props {
  profiles: Profiles;
  mappings: Mapping[];
  automations: Automation[];
  lastRfidUid: string | null;
  onSave: (id: string, input: ProfileInput) => Promise<boolean>;
  onActivate: (id: string) => Promise<boolean>;
  onDelete: (id: string) => Promise<boolean>;
}

export function ProfilesPanel({
  profiles: { profiles, active_id: activeId },
  mappings,
  automations,
  lastRfidUid,
  onSave,
  onActivate,
  onDelete,
}: Props) {
  // A new profile has its id before it is saved, so saving again does not create another one.
  const [id, setId] = useState(() => crypto.randomUUID() as string);
  const [name, setName] = useState("");
  const [rfidUid, setRfidUid] = useState("");

  const lostIds = [...new Set([...mappings, ...automations].map((macro) => macro.profile_id))]
    .filter((profileId) => profileId != null)
    .filter((profileId) => !profiles.some((p) => p.id === profileId));

  const isKnown = profiles.some((p) => p.id === id);
  const isLost = lostIds.includes(id);
  const card = rfidUid.trim();
  const cardOwner = profiles.find((p) => card !== "" && p.rfid_uid === card && p.id !== id);

  const edit = (profileId: string, profileName = "", uid = "") => {
    setId(profileId);
    setName(profileName);
    setRfidUid(uid);
  };
  const reset = () => edit(crypto.randomUUID());

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (await onSave(id, { name: name.trim(), rfid_uid: card || null })) {
      reset();
    }
  };

  const countMacros = (profileId: string) =>
    describeCounts({
      mapping: mappings.filter((m) => m.profile_id === profileId).length,
      automation: automations.filter((a) => a.profile_id === profileId).length,
    });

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
        <button type="submit">{isKnown ? "Save" : isLost ? "Restore" : "Add"}</button>
        {(isKnown || isLost) && (
          <button type="button" onClick={reset}>
            Cancel
          </button>
        )}
        {cardOwner && (
          <span>
            This card belongs to <strong>{cardOwner.name}</strong> and will be moved.
          </span>
        )}
      </form>

      <table>
        <thead>
          <tr>
            <th>Name</th>
            <th>RFID UID</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {profiles.map((p) => (
            <tr key={p.id}>
              <td>
                {p.name} {p.id === activeId && <span className="badge-ok">Active</span>}
              </td>
              <td>
                <code>{p.rfid_uid ?? "-"}</code>
              </td>
              <td>
                <button
                  type="button"
                  disabled={p.id === activeId}
                  onClick={() => void onActivate(p.id)}
                >
                  Use
                </button>{" "}
                <button type="button" onClick={() => edit(p.id, p.name, p.rfid_uid ?? "")}>
                  Edit
                </button>{" "}
                <DeleteButton
                  alsoDeletes={countMacros(p.id)}
                  disabled={p.id === DEFAULT_PROFILE_ID}
                  onDelete={() => onDelete(p.id)}
                />
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {lostIds.length > 0 && (
        <>
          <h2>Macros without a profile</h2>
          <p>
            This Gizmo does not have their profiles. Restore a profile to use its macros again, or
            delete them.
          </p>
          <table>
            <tbody>
              {lostIds.map((profileId) => (
                <tr key={profileId}>
                  <td>Unknown profile with {countMacros(profileId)}</td>
                  <td>
                    <button type="button" onClick={() => edit(profileId)}>
                      Restore
                    </button>{" "}
                    <DeleteButton
                      alsoDeletes={countMacros(profileId)}
                      onDelete={() => onDelete(profileId)}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </section>
  );
}
