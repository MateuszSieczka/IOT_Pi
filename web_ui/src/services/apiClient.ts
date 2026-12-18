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
  Profiles,
  SocketState,
  SpotifyAccount,
  WsMessage,
} from "../types/api";

function formatErrorDetail(detail: unknown, fallback: string): string {
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => {
        if (typeof item !== "object" || item === null) return null;
        const record = item as { loc?: unknown; msg?: unknown };
        if (typeof record.msg !== "string") return null;
        const loc = Array.isArray(record.loc)
          ? record.loc.filter((part) => part !== "body").join(".")
          : "";
        return loc ? `${loc}: ${record.msg}` : record.msg;
      })
      .filter((msg): msg is string => msg !== null);
    if (messages.length > 0) {
      return messages.join("; ");
    }
  }
  return fallback;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => ({}))) as { detail?: unknown };
    throw new Error(formatErrorDetail(body.detail, `HTTP ${res.status}`));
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

  getProfiles: () => request<Profiles | null>("/api/profiles"),
  saveProfile: (id: string, body: ProfileInput) =>
    request<Profile>(`/api/profiles/${id}`, { method: "PUT", body: JSON.stringify(body) }),
  deleteProfile: (id: string) => request<void>(`/api/profiles/${id}`, { method: "DELETE" }),

  listApps: () => request<AppConfig[]>("/api/apps"),
  createApp: (body: AppInput) =>
    request<AppConfig>("/api/apps", { method: "POST", body: JSON.stringify(body) }),
  updateApp: (id: number, body: AppInput) =>
    request<AppConfig>(`/api/apps/${id}`, { method: "PUT", body: JSON.stringify(body) }),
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

  getSpotifyAccount: () => request<SpotifyAccount | null>("/api/spotify/account"),
  openSpotifyLogin: () => request<void>("/api/spotify/login", { method: "POST" }),
  disconnectSpotify: () => request<void>("/api/spotify/login", { method: "DELETE" }),
  removeSpotifyAccount: () => request<void>("/api/spotify/account", { method: "DELETE" }),
};

const RECONNECT_MIN_DELAY_MS = 500;
const RECONNECT_MAX_DELAY_MS = 10_000;

function nextReconnectDelayMs(attempt: number): number {
  const base = Math.min(RECONNECT_MAX_DELAY_MS, RECONNECT_MIN_DELAY_MS * 2 ** attempt);
  const jitter = base * (0.85 + Math.random() * 0.3);
  return Math.round(jitter);
}

export function connectEventsSocket(
  onMessage: (msg: WsMessage) => void,
  onStateChange?: (state: SocketState) => void,
): () => void {
  let closed = false;
  let hasOpened = false;
  let attempt = 0;
  let socket: WebSocket | null = null;
  let retryTimer: number | null = null;

  const setState = (state: SocketState) => {
    if (!closed) {
      onStateChange?.(state);
    }
  };

  const clearRetry = () => {
    if (retryTimer !== null) {
      window.clearTimeout(retryTimer);
      retryTimer = null;
    }
  };

  const open = () => {
    if (closed) return;
    clearRetry();
    setState(hasOpened ? "reconnecting" : "connecting");
    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${protocol}//${window.location.host}/api/ws`);
    socket = ws;

    ws.onopen = () => {
      if (closed || socket !== ws) return;
      hasOpened = true;
      attempt = 0;
      setState("open");
    };

    ws.onmessage = (ev) => {
      if (closed || socket !== ws) return;
      try {
        onMessage(JSON.parse(ev.data) as WsMessage);
      } catch {
        // Ignore malformed server frame.
      }
    };

    ws.onclose = () => {
      if (closed || socket !== ws) return;
      socket = null;
      setState("reconnecting");
      const delay = nextReconnectDelayMs(attempt);
      attempt += 1;
      retryTimer = window.setTimeout(open, delay);
    };
  };

  const reconnectNow = () => {
    if (closed || retryTimer === null) return;
    attempt = 0;
    open();
  };

  const handleVisibilityChange = () => {
    if (document.visibilityState === "visible") {
      reconnectNow();
    }
  };

  document.addEventListener("visibilitychange", handleVisibilityChange);
  window.addEventListener("online", reconnectNow);

  open();

  return () => {
    closed = true;
    clearRetry();
    document.removeEventListener("visibilitychange", handleVisibilityChange);
    window.removeEventListener("online", reconnectNow);
    socket?.close();
    socket = null;
  };
}
