import { useEffect, useState } from "react";

import type { SpotifyAccount, SpotifyAccountState } from "../types/api";

const STATE_LABELS: Record<SpotifyAccountState, string> = {
  not_configured: "Client ID needed",
  disconnected: "Not connected",
  login_expired: "Login expired, connect again",
  connected: "Connected",
};

interface Props {
  gizmoOnline: boolean;
  account: SpotifyAccount | null;
  onSaveClientId: (clientId: string) => Promise<boolean>;
  onConnect: () => Promise<boolean>;
  onDisconnect: () => Promise<boolean>;
  onRemove: () => Promise<boolean>;
}

export function SpotifyPanel({
  gizmoOnline,
  account,
  onSaveClientId,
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
    <>
      <AccountSection
        account={account}
        onConnect={onConnect}
        onDisconnect={onDisconnect}
        onRemove={onRemove}
      />
      {!account.simulated && (
        <ApplicationSection account={account} onSaveClientId={onSaveClientId} />
      )}
    </>
  );
}

function AccountSection({
  account,
  onConnect,
  onDisconnect,
  onRemove,
}: Omit<Props, "gizmoOnline" | "account" | "onSaveClientId"> & { account: SpotifyAccount }) {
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
          <button
            type="button"
            disabled={account.state === "not_configured"}
            onClick={() => void onConnect()}
          >
            Connect
          </button>
          <span>The login page opens in your web browser.</span>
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

function ApplicationSection({ account, onSaveClientId }: Pick<Props, "onSaveClientId"> & {
  account: SpotifyAccount;
}) {
  const savedClientId = account.client_id ?? "";
  const [clientId, setClientId] = useState(savedClientId);

  useEffect(() => setClientId(savedClientId), [savedClientId]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void onSaveClientId(clientId.trim());
  };

  return (
    <section>
      <h2>Spotify application</h2>
      <form className="row" onSubmit={handleSubmit}>
        <label>
          Client ID:{" "}
          <input
            value={clientId}
            onChange={(e) => setClientId(e.target.value)}
            size={36}
            spellCheck={false}
          />
        </label>
        <button type="submit" disabled={clientId.trim() === savedClientId}>
          Save
        </button>
        {account.state === "connected" && clientId.trim() !== savedClientId && (
          <span>Saving another Client ID logs you out.</span>
        )}
      </form>
      <p>To get a Client ID, someone with Spotify Premium has to:</p>
      <ol>
        <li>
          create an application in the{" "}
          <a href="https://developer.spotify.com/dashboard" target="_blank" rel="noreferrer">
            Spotify Developer Dashboard
          </a>
          ,
        </li>
        <li>
          add this Redirect URI: <code>{account.redirect_uri}</code>,
        </li>
        <li>add your Spotify account in User Management (up to 5 people).</li>
      </ol>
      <p>Controlling the music also needs Premium on the account you connect.</p>
    </section>
  );
}
