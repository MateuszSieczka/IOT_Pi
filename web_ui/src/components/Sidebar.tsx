import { useEffect, useState } from "react";

import { useTheme } from "../hooks/useTheme";
import type { DaemonStatus, PressureTrend, SocketState, SpotifyAccount } from "../types/api";
import { APP_MODE_LABELS, MOOD_LABELS } from "../types/labels";
import {
  CardIcon,
  GizmoMark,
  MoonIcon,
  MusicIcon,
  SettingsIcon,
  SlidersIcon,
  SunIcon,
} from "./Icons";
import "./Sidebar.css";

export type Section = "profiles" | "macros" | "spotify";

const TREND_ARROW: Record<PressureTrend, string> = {
  falling: "↓",
  stable: "→",
  rising: "↑",
};

interface Props {
  section: Section;
  onSelectSection: (section: Section) => void;
  status: DaemonStatus | null;
  socketState: SocketState;
  lastRfidUid: string | null;
  spotifyAccount: SpotifyAccount | null;
  onSaveBroker: (host: string, port: number) => Promise<boolean>;
}

export function Sidebar({
  section,
  onSelectSection,
  status,
  socketState,
  lastRfidUid,
  spotifyAccount,
  onSaveBroker,
}: Props) {
  const [theme, setTheme] = useTheme();
  const [editingBroker, setEditingBroker] = useState(false);
  const [host, setHost] = useState(status?.broker_host ?? "");
  const [port, setPort] = useState(status ? String(status.broker_port) : "");

  useEffect(() => {
    if (status) {
      setHost(status.broker_host);
      setPort(String(status.broker_port));
    }
  }, [status?.broker_host, status?.broker_port]);

  const handleBrokerSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (await onSaveBroker(host.trim(), Number(port))) {
      setEditingBroker(false);
    }
  };

  const isReconnecting = socketState === "reconnecting";
  const isConnecting =
    socketState === "connecting" || status === null || status.connection_state === "connecting";
  const piOnline = !isReconnecting && (status?.pi_online ?? false);
  const mqttConnected = !isReconnecting && (status?.mqtt_connected ?? false);
  const activeProfile = piOnline ? status?.active_profile ?? null : null;
  const spotifyConnected = spotifyAccount?.state === "connected";

  const statusBadgeClass = piOnline
    ? "badge--ok"
    : isReconnecting || isConnecting
      ? "badge--warn"
      : "badge--off";
  const statusDotClass = piOnline
    ? "dot--green"
    : isReconnecting || isConnecting
      ? "dot--amber"
      : "dot--red";
  const statusLabel = piOnline && status
    ? APP_MODE_LABELS[status.pi_mode]
    : isReconnecting
      ? "Reconnecting…"
      : isConnecting
        ? "Connecting…"
        : "Offline";

  const brokerDotClass = mqttConnected
    ? "dot--green"
    : isReconnecting || isConnecting
      ? "dot--amber"
      : "dot--red";
  const brokerTitle = mqttConnected
    ? "MQTT connected"
    : isReconnecting || isConnecting
      ? "Connecting to MQTT broker"
      : "MQTT disconnected";

  return (
    <aside className="sidebar">
      <div className="brand">
        <div className="brand-id">
          <GizmoMark online={piOnline} />
          <span>Gizmo</span>
        </div>
        <span className={`badge ${statusBadgeClass}`}>
          <span className={`dot ${statusDotClass}`} />
          {statusLabel}
        </span>
      </div>

      <nav className="nav" aria-label="Main sections">
        <button
          type="button"
          className={`nav-item ${section === "profiles" ? "is-active" : ""}`}
          onClick={() => onSelectSection("profiles")}
        >
          <CardIcon />
          <span className="nav-item-label">Profiles</span>
          {activeProfile && <span className="nav-item-meta">{activeProfile}</span>}
        </button>

        <button
          type="button"
          className={`nav-item ${section === "macros" ? "is-active" : ""}`}
          onClick={() => onSelectSection("macros")}
        >
          <SlidersIcon />
          <span className="nav-item-label">Macros</span>
        </button>

        <button
          type="button"
          className={`nav-item ${section === "spotify" ? "is-active" : ""}`}
          onClick={() => onSelectSection("spotify")}
        >
          <MusicIcon />
          <span className="nav-item-label">Spotify</span>
          {spotifyAccount && (
            <span
              className={`dot ${spotifyConnected ? "dot--green" : spotifyAccount.state === "login_expired" ? "dot--amber" : ""}`}
            />
          )}
        </button>
      </nav>

      <div className="sidebar-footer">
        <div className="telemetry">
          <div className="telemetry-row">
            <span className="telemetry-label">Active</span>
            <span className="telemetry-value" title={status?.active_process ?? "*"}>
              <strong>{activeProfile ?? "—"}</strong> / {status?.active_app ?? "—"}
            </span>
          </div>

          {lastRfidUid && (
            <div className="telemetry-row">
              <span className="telemetry-label">Last RFID</span>
              <span className="telemetry-value mono">{lastRfidUid}</span>
            </div>
          )}

          {status?.environment && (
            <div className="telemetry-row">
              <span className="telemetry-label">Desk</span>
              <span className="telemetry-value">
                {status.environment.temperature_c.toFixed(1)}°C ·{" "}
                {Math.round(status.environment.humidity_pct)}% ·{" "}
                {Math.round(status.environment.pressure_hpa)}
                {status.vibe ? ` ${TREND_ARROW[status.vibe.pressure_trend]}` : ""}
              </span>
            </div>
          )}

          {status?.vibe && (
            <div className="telemetry-row">
              <span className="telemetry-label">Vibe</span>
              <span className="telemetry-value" title={status.vibe.reason.join(" · ")}>
                <strong>{MOOD_LABELS[status.vibe.mood]}</strong>
              </span>
            </div>
          )}
        </div>

        <div className="broker-card">
          <div className="broker-summary">
            <span className="broker-endpoint" title={brokerTitle}>
              <span className={`dot ${brokerDotClass}`} />
              <span>
                {status ? `${status.broker_host}:${status.broker_port}` : "Connecting…"}
              </span>
            </span>
            <button
              type="button"
              className="btn btn--ghost btn--icon"
              title="Broker settings"
              aria-expanded={editingBroker}
              onClick={() => setEditingBroker((open) => !open)}
            >
              <SettingsIcon />
            </button>
          </div>

          {editingBroker && (
            <form className="broker-form" onSubmit={(e) => void handleBrokerSubmit(e)}>
              <div className="broker-fields">
                <input
                  required
                  aria-label="RPi Broker IP"
                  placeholder="192.168.1.50"
                  value={host}
                  onChange={(e) => setHost(e.target.value)}
                />
                <input
                  required
                  aria-label="Port"
                  type="number"
                  min={1}
                  max={65535}
                  value={port}
                  onChange={(e) => setPort(e.target.value)}
                />
              </div>
              <div className="broker-actions">
                <a className="text-link" href="/docs" target="_blank" rel="noreferrer">
                  OpenAPI Docs
                </a>
                <button type="submit" className="btn btn--primary btn--sm">
                  Connect
                </button>
              </div>
            </form>
          )}
        </div>
        <div className="theme-row">
          <span className="telemetry-label">Theme</span>
          <div className="theme-switch" role="group" aria-label="Color theme">
            <button
              type="button"
              className={`theme-btn ${theme === "light" ? "is-active" : ""}`}
              title="Light theme"
              aria-label="Light theme"
              aria-pressed={theme === "light"}
              onClick={() => setTheme("light")}
            >
              <SunIcon width={14} height={14} />
            </button>
            <button
              type="button"
              className={`theme-btn ${theme === "dark" ? "is-active" : ""}`}
              title="Dark theme"
              aria-label="Dark theme"
              aria-pressed={theme === "dark"}
              onClick={() => setTheme("dark")}
            >
              <MoonIcon width={14} height={14} />
            </button>
          </div>
        </div>
      </div>
    </aside>
  );
}
