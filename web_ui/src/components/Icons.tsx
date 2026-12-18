import { useState, type MouseEvent, type SVGProps } from "react";

import "./Icons.css";

type IconProps = SVGProps<SVGSVGElement>;

function Icon({ children, ...props }: IconProps) {
  return (
    <svg
      width={16}
      height={16}
      viewBox="0 0 16 16"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.5}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      {...props}
    >
      {children}
    </svg>
  );
}

const ONLINE_REACTIONS = ["hop", "spin", "wiggle"] as const;
type Reaction = (typeof ONLINE_REACTIONS)[number] | "nudge";

/** Stylized silhouette of the physical Gizmo desk box: OLED screen, two buttons, and knob. */
export function GizmoMark({
  online = true,
  className,
  onClick,
  ...props
}: IconProps & { online?: boolean }) {
  const [reaction, setReaction] = useState<Reaction | null>(null);

  const handleClick = (event: MouseEvent<SVGSVGElement>) => {
    onClick?.(event);
    if (reaction !== null) {
      return;
    }
    if (online) {
      const next = ONLINE_REACTIONS[Math.floor(Math.random() * ONLINE_REACTIONS.length)] ?? "hop";
      setReaction(next);
    } else {
      setReaction("nudge");
    }
  };

  const classes = [
    "gizmo-mark",
    online ? "is-online" : "is-offline",
    reaction ? `is-${reaction}` : null,
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <svg
      width={30}
      height={30}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      className={classes}
      onClick={handleClick}
      onAnimationEnd={(event) => {
        if (event.target === event.currentTarget) {
          setReaction(null);
        }
      }}
      {...props}
    >
      <rect
        x={2.5}
        y={3}
        width={19}
        height={18}
        rx={4.5}
        stroke="currentColor"
        strokeWidth={1.5}
      />
      <rect
        className="gizmo-mark-screen"
        x={5.5}
        y={6}
        width={13}
        height={6.75}
        rx={1.75}
        fill="currentColor"
        fillOpacity={online ? 0.12 : 0.06}
        stroke="currentColor"
        strokeWidth={1.1}
      />
      <g className="gizmo-mark-gaze">
        <g className="gizmo-mark-blink">
          <rect
            className="gizmo-mark-eye"
            x={8.5}
            y={7.8}
            width={1.8}
            height={3.2}
            rx={0.9}
            fill="currentColor"
          />
          <rect
            className="gizmo-mark-eye"
            x={13.7}
            y={7.8}
            width={1.8}
            height={3.2}
            rx={0.9}
            fill="currentColor"
          />
        </g>
      </g>
      <circle
        className="gizmo-mark-btn"
        cx={7.3}
        cy={16.7}
        r={1.45}
        fill={online ? "var(--green)" : "var(--text-muted)"}
      />
      <circle
        className="gizmo-mark-btn"
        cx={11.3}
        cy={16.7}
        r={1.45}
        fill={online ? "var(--red)" : "var(--text-muted)"}
      />
      <circle cx={16.5} cy={16.7} r={2.2} stroke="currentColor" strokeWidth={1.4} />
      <line
        x1={17}
        y1={16.2}
        x2={17.9}
        y2={15.3}
        stroke="currentColor"
        strokeWidth={1.3}
        strokeLinecap="round"
      />
    </svg>
  );
}

export function CardIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <rect x={2} y={3.5} width={12} height={9} rx={1.75} />
      <path d="M2 6.5h12" />
      <path d="M5 9.75h2.5" />
    </Icon>
  );
}

export function SlidersIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M2.5 4.5h11M2.5 8h11M2.5 11.5h11" />
      <circle cx={5.5} cy={4.5} r={1.3} fill="var(--bg-sidebar)" />
      <circle cx={10.5} cy={8} r={1.3} fill="var(--bg-sidebar)" />
      <circle cx={7} cy={11.5} r={1.3} fill="var(--bg-sidebar)" />
    </Icon>
  );
}

export function MusicIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M6.5 11.75V4l6.5-1.25v7.75" />
      <circle cx={4.75} cy={11.75} r={1.75} />
      <circle cx={11.25} cy={10.5} r={1.75} />
    </Icon>
  );
}

export function WifiOffIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M2.5 2.5l11 11" />
      <path d="M5.5 10a4 4 0 0 1 5 0" />
      <path d="M2.5 6.8a8.5 8.5 0 0 1 3.4-1.7M9.6 5.1a8.5 8.5 0 0 1 3.9 1.7" />
      <circle cx={8} cy={12.5} r={0.8} fill="currentColor" stroke="none" />
    </Icon>
  );
}

export function PlusIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M8 3.25v9.5M3.25 8h9.5" />
    </Icon>
  );
}

export function SettingsIcon(props: IconProps) {
  return (
    <Icon viewBox="0 0 24 24" strokeWidth={2} {...props}>
      <path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z" />
      <circle cx={12} cy={12} r={3} />
    </Icon>
  );
}

export function SunIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <circle cx={8} cy={8} r={2.75} />
      <path d="M8 1.75v1.3M8 12.95v1.3M1.75 8h1.3M12.95 8h1.3M3.6 3.6l.95.95M11.45 11.45l.95.95M12.4 3.6l-.95.95M4.55 11.45l-.95.95" />
    </Icon>
  );
}

export function MoonIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M13.2 9.8A5.4 5.4 0 0 1 6.2 2.8a5.5 5.5 0 1 0 7 7Z" />
    </Icon>
  );
}
