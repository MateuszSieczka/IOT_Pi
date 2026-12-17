import { useState } from "react";

import type { SpotifyAccount, SpotifyAccountState } from "../types/api";
import { GizmoOffline } from "./GizmoOffline";

const STATE_LABELS: Record<SpotifyAccountState, string> = {
  disconnected: "Not connected",
  login_expired: "Login expired",
  connected: "Connected",
};

interface Props {
  gizmoOnline: boolean;
  account: SpotifyAccount | null;
  onConnect: () => Promise<boolean>;
  onDisconnect: () => Promise<boolean>;
  onRemove: () => Promise<boolean>;
}

export function SpotifyPanel({
  gizmoOnline,
  account,
  onConnect,
  onDisconnect,
  onRemove,
}: Props) {
  return (
    <div className="stack">
      <header className="page-header">
        <div>
          <h1 className="page-title">Spotify</h1>
          <p className="page-subtitle">
            Playback, recommendations, and listening history run directly on Gizmo.
          </p>
        </div>
      </header>

      {!gizmoOnline || !account ? (
        <GizmoOffline title="Spotify account">
          The Spotify account is stored on Gizmo. Turn it on to connect or manage it here.
        </GizmoOffline>
      ) : (
        <AccountCard
          account={account}
          onConnect={onConnect}
          onDisconnect={onDisconnect}
          onRemove={onRemove}
        />
      )}
    </div>
  );
}

function AccountCard({
  account,
  onConnect,
  onDisconnect,
  onRemove,
}: Omit<Props, "gizmoOnline" | "account"> & { account: SpotifyAccount }) {
  const [confirmingRemoval, setConfirmingRemoval] = useState(false);
  const connected = account.state === "connected";
  const badgeClass = connected
    ? "badge--ok"
    : account.state === "login_expired"
      ? "badge--warn"
      : "badge--off";
  const dotClass = connected
    ? "dot--green"
    : account.state === "login_expired"
      ? "dot--amber"
      : "dot--red";

  const handleRemove = async () => {
    if (await onRemove()) {
      setConfirmingRemoval(false);
    }
  };

  return (
    <section className="card">
      <div className="card-head">
        <div>
          <h2 className="card-title">
            {account.display_name ? account.display_name : "Spotify account"}
          </h2>
          {account.simulated && (
            <p className="card-desc">Simulated account (started with --spotify-mock)</p>
          )}
          {account.login_valid_until && (
            <p className="card-desc">
              Login valid until {new Date(account.login_valid_until).toLocaleDateString()}.
            </p>
          )}
        </div>
        <span className={`badge ${badgeClass}`}>
          <span className={`dot ${dotClass}`} />
          {STATE_LABELS[account.state]}
        </span>
      </div>

      {connected ? (
        <div className="row">
          <button type="button" className="btn" onClick={() => void onDisconnect()}>
            Disconnect
          </button>
          <button
            type="button"
            className="btn btn--ghost"
            onClick={() => setConfirmingRemoval(true)}
          >
            Remove account…
          </button>
        </div>
      ) : (
        <div className="stack">
          <p className="muted" style={{ margin: 0 }}>
            {account.state === "login_expired"
              ? "Your session expired. Sign in again to restore playback on Gizmo."
              : "Opens the Spotify sign-in page in your browser. Playback control requires Spotify Premium."}
          </p>
          <div>
            <button type="button" className="btn btn--primary" onClick={() => void onConnect()}>
              Connect Spotify
            </button>
          </div>
        </div>
      )}

      {connected && confirmingRemoval && (
        <div className="confirm-box">
          <p>
            This signs you out and permanently deletes everything Gizmo has learned about your
            listening history. To only sign out, use Disconnect instead.
          </p>
          <div className="row">
            <button
              type="button"
              className="btn btn--danger btn--sm"
              onClick={() => void handleRemove()}
            >
              Remove account
            </button>
            <button
              type="button"
              className="btn btn--ghost btn--sm"
              onClick={() => setConfirmingRemoval(false)}
            >
              Cancel
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
