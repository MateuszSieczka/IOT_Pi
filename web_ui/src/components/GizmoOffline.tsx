import { WifiOffIcon } from "./Icons";
import "./ProfilesPanel.css";

interface Props {
  title: string;
  /** What is kept on Gizmo and what it is needed for here. */
  children: React.ReactNode;
}

/** Replaces a panel that shows what only Gizmo knows. */
export function GizmoOffline({ title, children }: Props) {
  return (
    <section className="card offline-state">
      <div className="offline-icon">
        <WifiOffIcon />
      </div>
      <div className="row">
        <h2>{title}</h2>
        <span className="badge badge--off">Gizmo offline</span>
      </div>
      <p>{children}</p>
    </section>
  );
}
