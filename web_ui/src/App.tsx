import { useState } from "react";

import { AppsPanel } from "./components/AppsPanel";
import { AutomationsPanel } from "./components/AutomationsPanel";
import { MappingsPanel } from "./components/MappingsPanel";
import { ProfilesPanel } from "./components/ProfilesPanel";
import { SpotifyPanel } from "./components/SpotifyPanel";
import { StatusBar } from "./components/StatusBar";
import { useGizmoViewModel } from "./viewmodels/useGizmoViewModel";

type Tab = "mappings" | "profiles" | "apps" | "automations" | "spotify";

export function App() {
  const vm = useGizmoViewModel();
  const [tab, setTab] = useState<Tab>("mappings");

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
          {tab === "mappings" && (
            <MappingsPanel
              profiles={vm.profiles}
              apps={vm.apps}
              mappings={vm.mappings}
              onCreate={vm.createMapping}
              onUpdate={vm.updateMapping}
              onDelete={vm.deleteMapping}
            />
          )}
          {tab === "profiles" && (
            <ProfilesPanel
              profiles={vm.profiles}
              mappings={vm.mappings}
              automations={vm.automations}
              lastRfidUid={vm.lastRfidUid}
              onCreate={vm.createProfile}
              onUpdate={vm.updateProfile}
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
          {tab === "automations" && (
            <AutomationsPanel
              profiles={vm.profiles}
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
