import { useState } from "react";

import "./App.css";
import { MacrosSection } from "./components/MacrosSection";
import { ProfilesPanel } from "./components/ProfilesPanel";
import { type Section, Sidebar } from "./components/Sidebar";
import { SpotifyPanel } from "./components/SpotifyPanel";
import { useGizmoViewModel } from "./viewmodels/useGizmoViewModel";

export function App() {
  const vm = useGizmoViewModel();
  const [section, setSection] = useState<Section>("profiles");
  const gizmoOnline = vm.status?.pi_online ?? false;
  const gizmoConnecting =
    vm.socketState === "connecting" ||
    vm.status === null ||
    vm.status.connection_state === "connecting";
  const liveProfiles = gizmoOnline ? vm.profiles : null;
  const liveSpotify = gizmoOnline ? vm.spotifyAccount : null;

  return (
    <div className="shell">
      <Sidebar
        section={section}
        onSelectSection={setSection}
        status={vm.status}
        socketState={vm.socketState}
        lastRfidUid={vm.lastRfidUid}
        spotifyAccount={liveSpotify}
        onSaveBroker={vm.saveBroker}
      />

      <main className="workspace">
        <div className="workspace-inner">
          {vm.socketState === "reconnecting" && (
            <div className="banner banner--warn" role="status">
              <span>Connection to Gizmo daemon lost — reconnecting…</span>
            </div>
          )}

          {vm.error && (
            <div className="banner banner--error" role="alert">
              <span>{vm.error}</span>
              <button type="button" className="btn btn--ghost btn--sm" onClick={vm.clearError}>
                Dismiss
              </button>
            </div>
          )}

          {vm.loading ? (
            <div className="empty-state">Loading…</div>
          ) : (
            <>
              {section === "profiles" && (
                <ProfilesPanel
                  profiles={liveProfiles}
                  connecting={gizmoConnecting}
                  mappings={vm.mappings}
                  automations={vm.automations}
                  lastRfidUid={vm.lastRfidUid}
                  onSave={vm.saveProfile}
                  onDelete={vm.deleteProfile}
                />
              )}

              {section === "macros" && (
                <MacrosSection
                  profiles={liveProfiles}
                  connecting={gizmoConnecting}
                  apps={vm.apps}
                  mappings={vm.mappings}
                  automations={vm.automations}
                  activeProcess={vm.status?.active_process ?? null}
                  onCreateApp={vm.createApp}
                  onUpdateApp={vm.updateApp}
                  onDeleteApp={vm.deleteApp}
                  onCreateMapping={vm.createMapping}
                  onUpdateMapping={vm.updateMapping}
                  onDeleteMapping={vm.deleteMapping}
                  onCreateAutomation={vm.createAutomation}
                  onUpdateAutomation={vm.updateAutomation}
                  onDeleteAutomation={vm.deleteAutomation}
                />
              )}

              {section === "spotify" && (
                <SpotifyPanel
                  account={liveSpotify}
                  connecting={gizmoConnecting}
                  onConnect={vm.connectSpotify}
                  onDisconnect={vm.disconnectSpotify}
                  onRemove={vm.removeSpotifyAccount}
                />
              )}
            </>
          )}
        </div>
      </main>
    </div>
  );
}
