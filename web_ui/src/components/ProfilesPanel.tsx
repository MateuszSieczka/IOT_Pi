import { useRef, useState } from "react";

import type { Automation, Mapping, ProfileInput, Profiles } from "../types/api";
import { DeleteButton, describeCounts } from "./DeleteButton";
import { GizmoOffline } from "./GizmoOffline";
import "./ProfilesPanel.css";

/** Every Gizmo has this profile and goes back to it when the active one is deleted. */
const DEFAULT_PROFILE_ID = "97794510-20a5-4d6d-af43-f883a6479073";

interface Props {
  gizmoOnline: boolean;
  profiles: Profiles | null;
  mappings: Mapping[];
  automations: Automation[];
  lastRfidUid: string | null;
  onSave: (id: string, input: ProfileInput) => Promise<boolean>;
  onActivate: (id: string) => Promise<boolean>;
  onDelete: (id: string) => Promise<boolean>;
}

export function ProfilesPanel({
  gizmoOnline,
  profiles,
  mappings,
  automations,
  lastRfidUid,
  onSave,
  onActivate,
  onDelete,
}: Props) {
  return (
    <div className="stack">
      <header className="page-header">
        <div>
          <h1 className="page-title">Profiles & Cards</h1>
          <p className="page-subtitle">
            Stored on Gizmo. Tap a linked RFID card on the device to switch profiles.
          </p>
        </div>
      </header>

      {!gizmoOnline || !profiles ? (
        <GizmoOffline title="Profiles & Cards">
          Profiles and RFID cards are kept on Gizmo. Turn it on to view, switch, or edit them here.
        </GizmoOffline>
      ) : (
        <ProfilesContent
          profiles={profiles}
          mappings={mappings}
          automations={automations}
          lastRfidUid={lastRfidUid}
          onSave={onSave}
          onActivate={onActivate}
          onDelete={onDelete}
        />
      )}
    </div>
  );
}

interface ContentProps {
  profiles: Profiles;
  mappings: Mapping[];
  automations: Automation[];
  lastRfidUid: string | null;
  onSave: (id: string, input: ProfileInput) => Promise<boolean>;
  onActivate: (id: string) => Promise<boolean>;
  onDelete: (id: string) => Promise<boolean>;
}

function ProfilesContent({
  profiles: { profiles, active_id: activeId },
  mappings,
  automations,
  lastRfidUid,
  onSave,
  onActivate,
  onDelete,
}: ContentProps) {
  // A new profile has its id before it is saved, so saving again does not create another one.
  const [id, setId] = useState(() => crypto.randomUUID() as string);
  const [name, setName] = useState("");
  const [rfidUid, setRfidUid] = useState("");
  const nameInputRef = useRef<HTMLInputElement>(null);

  const lostIds = [...new Set([...mappings, ...automations].map((macro) => macro.profile_id))]
    .filter((profileId): profileId is string => profileId != null)
    .filter((profileId) => !profiles.some((p) => p.id === profileId));

  const editingProfile = profiles.find((p) => p.id === id) ?? null;
  const isLost = lostIds.includes(id);
  const card = rfidUid.trim();
  const cardOwner = profiles.find((p) => card !== "" && p.rfid_uid === card && p.id !== id);

  const edit = (profileId: string, profileName = "", uid = "") => {
    setId(profileId);
    setName(profileName);
    setRfidUid(uid);
    nameInputRef.current?.focus();
  };
  const reset = () => {
    setId(crypto.randomUUID());
    setName("");
    setRfidUid("");
  };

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

  const formHeading = editingProfile
    ? `Edit "${editingProfile.name}"`
    : isLost
      ? "Restore profile"
      : "Add profile";

  return (
    <div className="stack">
      <section className="card card--flush">
        <div className="profile-list">
          {profiles.map((p) => {
            const isActive = p.id === activeId;
            const isDefault = p.id === DEFAULT_PROFILE_ID;
            const macroSummary = countMacros(p.id);
            return (
              <div className={`profile-row ${isActive ? "is-active" : ""}`} key={p.id}>
                <div className="profile-main">
                  <div className="profile-title">
                    <span>{p.name}</span>
                    {isActive && (
                      <span className="badge badge--ok">
                        <span className="dot dot--green" />
                        Active
                      </span>
                    )}
                    {isDefault && <span className="badge">Default</span>}
                  </div>
                  <div className="profile-meta">
                    {p.rfid_uid ? (
                      <span className="code-pill">{p.rfid_uid}</span>
                    ) : (
                      <span className="subtle">No RFID card</span>
                    )}
                    <span>{macroSummary ?? "No macros"}</span>
                  </div>
                </div>

                <div className="cell-actions">
                  <button
                    type="button"
                    className="btn btn--sm"
                    disabled={isActive}
                    onClick={() => void onActivate(p.id)}
                  >
                    Use
                  </button>
                  <button
                    type="button"
                    className="btn btn--ghost btn--sm"
                    onClick={() => edit(p.id, p.name, p.rfid_uid ?? "")}
                  >
                    Edit
                  </button>
                  <DeleteButton
                    alsoDeletes={macroSummary}
                    disabled={isDefault}
                    onDelete={() => onDelete(p.id)}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </section>

      <section className="card">
        <div className="card-head">
          <div>
            <h2 className="card-title">{formHeading}</h2>
            {isLost && (
              <p className="card-desc">
                Recreates the profile on Gizmo with its original ID so its macros work again.
              </p>
            )}
          </div>
        </div>

        <form className="stack" onSubmit={(e) => void handleSubmit(e)}>
          <div className="form-grid">
            <label className="field field--grow">
              <span className="field-label">Profile name</span>
              <input
                ref={nameInputRef}
                required
                placeholder="e.g. Gaming, Focus"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </label>

            <label className="field field--grow">
              <span className="field-label">RFID card UID (optional)</span>
              <input
                className="mono"
                placeholder="Scan a card or leave empty"
                value={rfidUid}
                onChange={(e) => setRfidUid(e.target.value)}
              />
            </label>

            <button
              type="button"
              className="btn"
              disabled={!lastRfidUid}
              onClick={() => lastRfidUid && setRfidUid(lastRfidUid)}
            >
              {lastRfidUid ? `Use ${lastRfidUid}` : "Use last RFID"}
            </button>

            <button type="submit" className="btn btn--primary">
              {editingProfile ? "Save" : isLost ? "Restore" : "Add"}
            </button>

            {(editingProfile || isLost) && (
              <button type="button" className="btn btn--ghost" onClick={reset}>
                Cancel
              </button>
            )}
          </div>

          {cardOwner && (
            <div className="banner banner--warn">
              <span>
                This card currently belongs to <strong>{cardOwner.name}</strong> and will be moved.
              </span>
            </div>
          )}
        </form>
      </section>

      {lostIds.length > 0 && (
        <section className="card card--warn">
          <div className="card-head">
            <div>
              <h2 className="card-title">Macros without a profile</h2>
              <p className="card-desc">
                This Gizmo does not have their profiles. Restore a profile to reconnect its macros,
                or remove them.
              </p>
            </div>
          </div>

          <div className="profile-list">
            {lostIds.map((profileId) => {
              const summary = countMacros(profileId);
              return (
                <div className="profile-row" key={profileId}>
                  <div className="profile-main">
                    <div className="profile-title">
                      <span>Unknown profile</span>
                      <span className="badge badge--warn">{summary}</span>
                    </div>
                  </div>
                  <div className="cell-actions">
                    <button type="button" className="btn btn--sm" onClick={() => edit(profileId)}>
                      Restore
                    </button>
                    <DeleteButton alsoDeletes={summary} onDelete={() => onDelete(profileId)} />
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}
    </div>
  );
}
