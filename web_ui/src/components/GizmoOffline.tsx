interface Props {
  title: string;
  /** What is kept on Gizmo and what it is needed for here. */
  children: React.ReactNode;
}

/** Replaces a panel that shows what only Gizmo knows. */
export function GizmoOffline({ title, children }: Props) {
  return (
    <section>
      <h2>{title}</h2>
      <p>
        <span className="badge-off">Gizmo is offline</span> {children}
      </p>
    </section>
  );
}
