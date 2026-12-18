import { WifiOffIcon } from "./Icons";
import "./ProfilesPanel.css";

interface Props {
  title: string;
  connecting?: boolean;
  /** What is kept on Gizmo and what it is needed for here. */
  children: React.ReactNode;
}

/** Replaces a panel that shows what only Gizmo knows. */
export function GizmoOffline({ title, connecting = false, children }: Props) {
  return (
    <section className="card offline-state">
      <div className="offline-icon">
        <WifiOffIcon />
      </div>
      <div className="row">
        <h2>{title}</h2>
        <span className={`badge ${connecting ? "badge--warn" : "badge--off"}`}>
          {connecting ? "Connecting…" : "Gizmo offline"}
        </span>
      </div>
      <p>{connecting ? "Waiting for Gizmo to connect…" : children}</p>
    </section>
  );
}
