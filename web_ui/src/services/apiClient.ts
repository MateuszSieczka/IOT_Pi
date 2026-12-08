import type {
  AppConfig,
  AppInput,
  Automation,
  AutomationInput,
  BrokerSettings,
  DaemonStatus,
  Mapping,
  MappingInput,
  Profile,
  ProfileInput,
  WsMessage,
} from "../types/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const detail = typeof body.detail === "string" ? body.detail : `HTTP ${res.status}`;
    throw new Error(detail);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export const apiClient = {
  getStatus: () => request<DaemonStatus>("/api/status"),
  updateBroker: (body: BrokerSettings) =>
    request<BrokerSettings>("/api/settings/broker", {
      method: "PUT",
      body: JSON.stringify(body),
    }),

  listProfiles: () => request<Profile[]>("/api/profiles"),
  createProfile: (body: ProfileInput) =>
    request<Profile>("/api/profiles", { method: "POST", body: JSON.stringify(body) }),
  updateProfile: (id: number, body: ProfileInput) =>
    request<Profile>(`/api/profiles/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  deleteProfile: (id: number) => request<void>(`/api/profiles/${id}`, { method: "DELETE" }),

  listApps: () => request<AppConfig[]>("/api/apps"),
  createApp: (body: AppInput) =>
    request<AppConfig>("/api/apps", { method: "POST", body: JSON.stringify(body) }),
  deleteApp: (id: number) => request<void>(`/api/apps/${id}`, { method: "DELETE" }),

  listMappings: () => request<Mapping[]>("/api/mappings"),
  createMapping: (body: MappingInput) =>
    request<Mapping>("/api/mappings", { method: "POST", body: JSON.stringify(body) }),
  updateMapping: (id: number, body: MappingInput) =>
    request<Mapping>(`/api/mappings/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  deleteMapping: (id: number) => request<void>(`/api/mappings/${id}`, { method: "DELETE" }),

  listAutomations: () => request<Automation[]>("/api/automations"),
  createAutomation: (body: AutomationInput) =>
    request<Automation>("/api/automations", { method: "POST", body: JSON.stringify(body) }),
  updateAutomation: (id: number, body: AutomationInput) =>
    request<Automation>(`/api/automations/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  deleteAutomation: (id: number) => request<void>(`/api/automations/${id}`, { method: "DELETE" }),
};

export function connectEventsSocket(onMessage: (msg: WsMessage) => void): () => void {
  let closed = false;
  let socket: WebSocket | null = null;
  let retryTimer: number | null = null;

  const open = () => {
    if (closed) return;
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    socket = new WebSocket(`${protocol}//${window.location.host}/api/ws`);
    socket.onmessage = (ev) => {
      try {
        onMessage(JSON.parse(ev.data) as WsMessage);
      } catch {
        // Ignore malformed server frame.
      }
    };
    socket.onclose = () => {
      if (!closed) {
        retryTimer = window.setTimeout(open, 2000);
      }
    };
  };

  open();

  return () => {
    closed = true;
    if (retryTimer !== null) window.clearTimeout(retryTimer);
    socket?.close();
  };
}
