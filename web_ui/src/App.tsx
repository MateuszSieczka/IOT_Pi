import { useState } from "react";

import { AppsPanel } from "./components/AppsPanel";
import { AutomationsPanel } from "./components/AutomationsPanel";
import { GizmoOffline } from "./components/GizmoOffline";
import { MappingsPanel } from "./components/MappingsPanel";
import { ProfilesPanel } from "./components/ProfilesPanel";
import { SpotifyPanel } from "./components/SpotifyPanel";
import { StatusBar } from "./components/StatusBar";
import { useGizmoViewModel } from "./viewmodels/useGizmoViewModel";

type Tab = "mappings" | "profiles" | "apps" | "automations" | "spotify";

const NEEDS_PROFILES: ReadonlySet<Tab> = new Set(["mappings", "profiles", "automations"]);

export function App() {
  const vm = useGizmoViewModel();
  const [tab, setTab] = useState<Tab>("mappings");
  const gizmoOnline = vm.status?.pi_online ?? false;
  const profilesUnavailable = tab === "profiles" ? !gizmoOnline || !vm.profiles : !vm.profiles;

  return (
    <div className="container">
      <h1>Gizmo Control Panel</h1>

      {vm.error && (
        <div className="error">
          {vm.error}{" "}
          <button type="button" onClick={vm.clearError}>
            Dismiss
          </button>
        </div>
      )}

      <StatusBar
        status={vm.status}
        lastRfidUid={vm.lastRfidUid}
        onSaveBroker={vm.saveBroker}
      />

      <div className="tabs">
        {(["mappings", "profiles", "apps", "automations", "spotify"] as const).map((t) => (
          <button
            key={t}
            type="button"
            className={tab === t ? "active" : ""}
            onClick={() => setTab(t)}
          >
            {t}
          </button>
        ))}
      </div>

      {vm.loading ? (
        <p>Loading...</p>
      ) : (
        <>
          {profilesUnavailable && NEEDS_PROFILES.has(tab) && (
            <GizmoOffline title="Profiles">
              Profiles are kept on Gizmo, and macros belong to them. Turn it on to edit them here.
            </GizmoOffline>
          )}
          {tab === "mappings" && vm.profiles && (
            <MappingsPanel
              profiles={vm.profiles.profiles}
              apps={vm.apps}
              mappings={vm.mappings}
              onCreate={vm.createMapping}
              onUpdate={vm.updateMapping}
              onDelete={vm.deleteMapping}
            />
          )}
          {tab === "profiles" && gizmoOnline && vm.profiles && (
            <ProfilesPanel
              profiles={vm.profiles}
              mappings={vm.mappings}
              automations={vm.automations}
              lastRfidUid={vm.lastRfidUid}
              onSave={vm.saveProfile}
              onActivate={vm.activateProfile}
              onDelete={vm.deleteProfile}
            />
          )}
          {tab === "apps" && (
            <AppsPanel
              apps={vm.apps}
              mappings={vm.mappings}
              activeProcess={vm.status?.active_process ?? null}
              onCreate={vm.createApp}
              onUpdate={vm.updateApp}
              onDelete={vm.deleteApp}
            />
          )}
          {tab === "automations" && vm.profiles && (
            <AutomationsPanel
              profiles={vm.profiles.profiles}
              apps={vm.apps}
              automations={vm.automations}
              onCreate={vm.createAutomation}
              onUpdate={vm.updateAutomation}
              onDelete={vm.deleteAutomation}
            />
          )}
          {tab === "spotify" && (
            <SpotifyPanel
              gizmoOnline={vm.status?.pi_online ?? false}
              account={vm.spotifyAccount}
              onConnect={vm.connectSpotify}
              onDisconnect={vm.disconnectSpotify}
              onRemove={vm.removeSpotifyAccount}
            />
          )}
        </>
      )}
    </div>
  );
}
