import { useEffect, useState, type ReactNode } from "react";
import type { Status } from "./api";
import { STATUSES } from "./format";

const PATHS = {
  shield: "M12 3l8 3v6c0 4.5-3.4 8.2-8 9-4.6-.8-8-4.5-8-9V6l8-3z",
  sun: "M12 8a4 4 0 100 8 4 4 0 000-8zM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
  moon: "M20 14.5A8 8 0 019.5 4a8 8 0 1010.5 10.5z",
  chevron: "M6 9l6 6 6-6",
  right: "M9 6l6 6-6 6",
  left: "M15 6l-6 6 6 6",
  arrow: "M5 12h14M13 6l6 6-6 6",
  search: "M11 4a7 7 0 100 14 7 7 0 000-14zM20 20l-4-4",
  close: "M6 6l12 12M18 6L6 18",
  copy: "M9 9h10v10H9zM5 15V5h10",
  check: "M5 12.5l4.5 4.5L19 7",
};

export function Icon({
  name,
  size = 16,
  className,
}: Readonly<{ name: keyof typeof PATHS; size?: number; className?: string }>) {
  return (
    <svg
      className={className}
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={PATHS[name]} pathLength={1} />
    </svg>
  );
}

export function StatusPill({ status }: Readonly<{ status: Status }>) {
  return (
    <span className={`pill status-${status}`}>
      <span className="dot" />
      {STATUSES[status]}
    </span>
  );
}

/** A button that copies its text, and shows a tick for a moment after. */
export function CopyButton({
  text,
  label,
  className = "copy-icon",
  children,
}: Readonly<{
  text: string;
  label: string;
  className?: string;
  children?: ReactNode;
}>) {
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => {
      setCopied(false);
    }, 1400);
    return () => {
      clearTimeout(timer);
    };
  }, [copied]);

  return (
    <button
      type="button"
      className={copied ? `${className} copied` : className}
      title={`Copy ${label}`}
      aria-label={copied ? `Copied ${label}` : `Copy ${label}`}
      onClick={() => {
        void navigator.clipboard.writeText(text);
        setCopied(true);
      }}
    >
      {children}
      <Icon name={copied ? "check" : "copy"} size={13} />
    </button>
  );
}

export function CopyId({ id }: Readonly<{ id: string }>) {
  return (
    <CopyButton text={id} label={`claim ID ${id}`} className="copy-id">
      {id}
    </CopyButton>
  );
}

/** A section that opens to its full height, and is inert while closed. */
export function Collapse({
  open,
  children,
}: Readonly<{ open: boolean; children: ReactNode }>) {
  return (
    <div className={open ? "collapse open" : "collapse"} inert={!open}>
      <div>{children}</div>
    </div>
  );
}

export function Split({
  paid,
  claimed,
  extra,
}: Readonly<{ paid: number; claimed: number; extra?: ReactNode }>) {
  const share = claimed > 0 ? Math.round((paid / claimed) * 100) : 0;
  return (
    <div className="split">
      <div className="bar">
        <div className="bar-fill" style={{ width: `${String(share)}%` }} />
      </div>
      <div className="legend">{extra}</div>
    </div>
  );
}
