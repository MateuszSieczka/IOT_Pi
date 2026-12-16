import { useEffect, useState } from "react";

import type { DaemonStatus, PressureTrend } from "../types/api";

const TREND_ARROW: Record<PressureTrend, string> = {
  falling: "↓",
  stable: "→",
  rising: "↑",
};

interface Props {
  status: DaemonStatus | null;
  lastRfidUid: string | null;
  onSaveBroker: (host: string, port: number) => Promise<boolean>;
}

export function StatusBar({ status, lastRfidUid, onSaveBroker }: Props) {
  const [host, setHost] = useState(status?.broker_host ?? "127.0.0.1");
  const [port, setPort] = useState(String(status?.broker_port ?? 1883));

  useEffect(() => {
    if (status) {
      setHost(status.broker_host);
      setPort(String(status.broker_port));
    }
  }, [status?.broker_host, status?.broker_port]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const parsedPort = Number(port) || 1883;
    void onSaveBroker(host.trim(), parsedPort);
  };

  return (
    <section>
      <div className="row">
        <span>
          MQTT:{" "}
          <span className={status?.mqtt_connected ? "badge-ok" : "badge-off"}>
            {status?.mqtt_connected ? "Connected" : "Disconnected"}
          </span>
        </span>
        <span>|</span>
        <span>
          RPi:{" "}
          <span className={status?.pi_online ? "badge-ok" : "badge-off"}>
            {status?.pi_online ? `Online (${status.pi_mode})` : "Offline"}
          </span>
        </span>
        <span>|</span>
        <span>
          Active: <strong>{status?.active_profile ?? "-"}</strong> /{" "}
          <strong>{status?.active_app ?? "-"}</strong> (<code>{status?.active_process ?? "*"}</code>)
        </span>
        <span>|</span>
        <span>
          Last RFID: <code>{lastRfidUid ?? "none"}</code>
        </span>
        <span>|</span>
        <span>
          Env:{" "}
          {status?.environment ? (
            <code>
              {status.environment.temperature_c.toFixed(1)}°C ·{" "}
              {Math.round(status.environment.pressure_hpa)} hPa
              {status.vibe ? ` ${TREND_ARROW[status.vibe.pressure_trend]}` : ""} ·{" "}
              {Math.round(status.environment.humidity_pct)}%
            </code>
          ) : (
            <code>none</code>
          )}
        </span>
        {status?.vibe && (
          <>
            <span>|</span>
            <span title={status.vibe.reason}>
              Vibe: <strong>{status.vibe.mood}</strong>
            </span>
          </>
        )}
      </div>

      <form className="row" onSubmit={handleSubmit}>
        <label>
          RPi Broker IP:{" "}
          <input
            value={host}
            onChange={(e) => setHost(e.target.value)}
            placeholder="e.g. 192.168.1.50"
            size={18}
          />
        </label>
        <label>
          Port:{" "}
          <input
            value={port}
            onChange={(e) => setPort(e.target.value)}
            size={5}
            type="number"
            min={1}
            max={65535}
          />
        </label>
        <button type="submit">Connect</button>
        <a href="/docs" target="_blank" rel="noreferrer">
          OpenAPI Docs
        </a>
      </form>
    </section>
  );
}
