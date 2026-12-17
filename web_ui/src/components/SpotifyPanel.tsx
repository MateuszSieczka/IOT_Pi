import { useState } from "react";

import type { SpotifyAccount, SpotifyAccountState } from "../types/api";

const STATE_LABELS: Record<SpotifyAccountState, string> = {
  disconnected: "Not connected",
  login_expired: "Login expired, connect again",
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
  if (!gizmoOnline || !account) {
    return (
      <section>
        <h2>Spotify account</h2>
        <p>
          <span className="badge-off">Gizmo is offline</span> The account is kept on Gizmo. Turn it
          on to manage the account here.
        </p>
      </section>
    );
  }
  return (
    <AccountSection
      account={account}
      onConnect={onConnect}
      onDisconnect={onDisconnect}
      onRemove={onRemove}
    />
  );
}

function AccountSection({
  account,
  onConnect,
  onDisconnect,
  onRemove,
}: Omit<Props, "gizmoOnline" | "account"> & { account: SpotifyAccount }) {
  const [confirmingRemoval, setConfirmingRemoval] = useState(false);
  const connected = account.state === "connected";

  const handleRemove = async () => {
    if (await onRemove()) {
      setConfirmingRemoval(false);
    }
  };

  return (
    <section>
      <h2>Spotify account</h2>
      <p>
        <span className={connected ? "badge-ok" : "badge-off"}>{STATE_LABELS[account.state]}</span>
        {account.display_name && (
          <>
            {" "}
            as <strong>{account.display_name}</strong>
          </>
        )}
        {account.simulated && " (simulated account, started with --spotify-mock)"}
      </p>
      {account.login_valid_until && (
        <p>
          Spotify will ask you to log in again after{" "}
          {new Date(account.login_valid_until).toLocaleDateString()}.
        </p>
      )}

      {connected ? (
        <div className="row">
          <button type="button" onClick={() => void onDisconnect()}>
            Disconnect
          </button>
          <button type="button" onClick={() => setConfirmingRemoval(true)}>
            Remove account...
          </button>
        </div>
      ) : (
        <div className="row">
          <button type="button" onClick={() => void onConnect()}>
            Connect
          </button>
          <span>
            The login page opens in your web browser. Controlling the music needs Spotify Premium.
          </span>
        </div>
      )}

      {connected && confirmingRemoval && (
        <div className="error">
          <p>
            This logs you out and deletes everything Gizmo has learned about your listening. It
            cannot be undone. To only log out, use Disconnect.
          </p>
          <div className="row">
            <button type="button" onClick={() => void handleRemove()}>
              Remove account
            </button>
            <button type="button" onClick={() => setConfirmingRemoval(false)}>
              Cancel
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
