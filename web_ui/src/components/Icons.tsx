import type { SVGProps } from "react";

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

/** Stylized silhouette of the physical Gizmo desk box: OLED screen, two buttons, and knob. */
export function GizmoMark(props: IconProps) {
  return (
    <svg
      width={22}
      height={22}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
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
        x={5.5}
        y={6}
        width={13}
        height={6.75}
        rx={1.75}
        fill="currentColor"
        fillOpacity={0.12}
        stroke="currentColor"
        strokeWidth={1.1}
      />
      <line x1={9.4} y1={8.1} x2={9.4} y2={10.7} stroke="currentColor" strokeWidth={1.6} strokeLinecap="round" />
      <line x1={14.6} y1={8.1} x2={14.6} y2={10.7} stroke="currentColor" strokeWidth={1.6} strokeLinecap="round" />
      <circle cx={7.3} cy={16.7} r={1.45} fill="var(--green)" />
      <circle cx={11.3} cy={16.7} r={1.45} fill="var(--red)" />
      <circle cx={16.5} cy={16.7} r={2.2} stroke="currentColor" strokeWidth={1.4} />
      <line x1={17} y1={16.2} x2={17.9} y2={15.3} stroke="currentColor" strokeWidth={1.3} strokeLinecap="round" />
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
    <Icon {...props}>
      <circle cx={8} cy={8} r={2.1} />
      <path d="M8 2.25v1.4M8 12.35v1.4M2.25 8h1.4M12.35 8h1.4M3.9 3.9l1 1M11.1 11.1l1 1M12.1 3.9l-1 1M4.9 11.1l-1 1" />
    </Icon>
  );
}
