import { useCallback, useEffect, useState } from "react";

import { apiClient, connectEventsSocket } from "../services/apiClient";
import type {
  AppConfig,
  AppInput,
  Automation,
  AutomationInput,
  DaemonStatus,
  Mapping,
  MappingInput,
  ProfileInput,
  Profiles,
  SpotifyAccount,
} from "../types/api";

/** MVVM ViewModel holding daemon state and exposing typed commands to views. */
export function useGizmoViewModel() {
  const [status, setStatus] = useState<DaemonStatus | null>(null);
  const [profiles, setProfiles] = useState<Profiles | null>(null);
  const [apps, setApps] = useState<AppConfig[]>([]);
  const [mappings, setMappings] = useState<Mapping[]>([]);
  const [automations, setAutomations] = useState<Automation[]>([]);
  const [spotifyAccount, setSpotifyAccount] = useState<SpotifyAccount | null>(null);
  const [lastRfidUid, setLastRfidUid] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const refreshAll = useCallback(async () => {
    try {
      const [st, appList, mapList, autoList] = await Promise.all([
        apiClient.getStatus(),
        apiClient.listApps(),
        apiClient.listMappings(),
        apiClient.listAutomations(),
      ]);
      setStatus(st);
      setLastRfidUid(st.last_rfid_uid);
      setApps(appList);
      setMappings(mapList);
      setAutomations(autoList);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  const attempt = useCallback(async (action: () => Promise<unknown>): Promise<boolean> => {
    setError(null);
    try {
      await action();
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      return false;
    }
  }, []);

  const runCommand = useCallback(
    (action: () => Promise<unknown>) =>
      attempt(async () => {
        await action();
        await refreshAll();
      }),
    [attempt, refreshAll],
  );

  useEffect(() => {
    void refreshAll();
    // Later changes come from Gizmo through the socket and must not be overwritten by these.
    void attempt(async () => {
      const known = await apiClient.getProfiles();
      setProfiles((announced) => announced ?? known);
    });
    void attempt(async () => {
      const account = await apiClient.getSpotifyAccount();
      setSpotifyAccount((announced) => announced ?? account);
    });
    return connectEventsSocket((msg) => {
      if (msg.event === "status") {
        setStatus(msg.data);
        if (msg.data.last_rfid_uid) {
          setLastRfidUid(msg.data.last_rfid_uid);
        }
      } else if (msg.event === "rfid") {
        setLastRfidUid(msg.data.uid);
      } else if (msg.event === "profiles") {
        setProfiles(msg.data);
      } else if (msg.event === "spotify_account") {
        setSpotifyAccount(msg.data);
      }
    });
  }, [attempt, refreshAll]);

  return {
    status,
    profiles,
    apps,
    mappings,
    automations,
    spotifyAccount,
    lastRfidUid,
    error,
    loading,
    clearError: () => setError(null),
    saveBroker: (host: string, port: number) =>
      runCommand(() => apiClient.updateBroker({ host, port })),
    saveProfile: (id: string, input: ProfileInput) =>
      attempt(() => apiClient.saveProfile(id, input)),
    activateProfile: (id: string) => attempt(() => apiClient.activateProfile(id)),
    deleteProfile: (id: string) => runCommand(() => apiClient.deleteProfile(id)),
    createApp: (input: AppInput) => runCommand(() => apiClient.createApp(input)),
    updateApp: (id: number, input: AppInput) => runCommand(() => apiClient.updateApp(id, input)),
    deleteApp: (id: number) => runCommand(() => apiClient.deleteApp(id)),
    createMapping: (input: MappingInput) => runCommand(() => apiClient.createMapping(input)),
    updateMapping: (id: number, input: MappingInput) =>
      runCommand(() => apiClient.updateMapping(id, input)),
    deleteMapping: (id: number) => runCommand(() => apiClient.deleteMapping(id)),
    createAutomation: (input: AutomationInput) =>
      runCommand(() => apiClient.createAutomation(input)),
    updateAutomation: (id: number, input: AutomationInput) =>
      runCommand(() => apiClient.updateAutomation(id, input)),
    deleteAutomation: (id: number) => runCommand(() => apiClient.deleteAutomation(id)),
    connectSpotify: () => attempt(() => apiClient.openSpotifyLogin()),
    disconnectSpotify: () => attempt(() => apiClient.disconnectSpotify()),
    removeSpotifyAccount: () => attempt(() => apiClient.removeSpotifyAccount()),
  };
}
