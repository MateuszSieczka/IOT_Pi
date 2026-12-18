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
  SocketState,
  SpotifyAccount,
} from "../types/api";

/** MVVM ViewModel holding daemon state and exposing typed commands to views. */
export function useGizmoViewModel() {
  const [status, setStatus] = useState<DaemonStatus | null>(null);
  const [socketState, setSocketState] = useState<SocketState>("connecting");
  const [profiles, setProfiles] = useState<Profiles | null>(null);
  const [apps, setApps] = useState<AppConfig[]>([]);
  const [mappings, setMappings] = useState<Mapping[]>([]);
  const [automations, setAutomations] = useState<Automation[]>([]);
  const [spotifyAccount, setSpotifyAccount] = useState<SpotifyAccount | null>(null);
  const [lastRfidUid, setLastRfidUid] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [configLoading, setConfigLoading] = useState<boolean>(true);

  const refreshConfig = useCallback(async () => {
    try {
      const [appList, mapList, autoList] = await Promise.all([
        apiClient.listApps(),
        apiClient.listMappings(),
        apiClient.listAutomations(),
      ]);
      setApps(appList);
      setMappings(mapList);
      setAutomations(autoList);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setConfigLoading(false);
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
        await refreshConfig();
      }),
    [attempt, refreshConfig],
  );

  useEffect(() => {
    void refreshConfig();
    return connectEventsSocket(
      (msg) => {
        if (msg.event === "snapshot") {
          setStatus(msg.data.status);
          setProfiles(msg.data.profiles);
          setSpotifyAccount(msg.data.spotify_account);
          if (msg.data.status.last_rfid_uid) {
            setLastRfidUid(msg.data.status.last_rfid_uid);
          }
        } else if (msg.event === "status") {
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
      },
      setSocketState,
    );
  }, [refreshConfig]);

  const loading = configLoading || (status === null && error === null && socketState === "connecting");

  return {
    status,
    socketState,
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
      attempt(() => apiClient.updateBroker({ host, port })),
    saveProfile: (id: string, input: ProfileInput) =>
      attempt(() => apiClient.saveProfile(id, input)),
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
