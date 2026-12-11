"use client";

import { AlertTriangle, CheckCircle2, Info, XCircle } from "lucide-react";
import { cn } from "@/lib/utils";
import { useAuth } from "@/providers/auth-provider";
import type { AssessmentStatus } from "@/lib/machgrc-types";

const WRITE_ROLES = new Set(["super_admin", "admin", "compliance_manager"]);

/** Roles that may select frameworks, assess, accept suggestions, edit the POA&M / system profile, generate deliverables. */
export function useCanWrite(): boolean {
  const { userInfo } = useAuth();
  return !!userInfo?.role && WRITE_ROLES.has(userInfo.role);
}

export const STATUS_ORDER: AssessmentStatus[] = ["met", "partially_met", "not_met", "not_applicable", "not_assessed"];

export const STATUS_LABEL: Record<AssessmentStatus, string> = {
  met: "Met",
  partially_met: "Partially met",
  not_met: "Not met",
  not_applicable: "Not applicable",
  not_assessed: "Not assessed",
};

const SEGMENT_COLOR: Record<AssessmentStatus, string> = {
  met: "bg-success",
  partially_met: "bg-warning",
  not_met: "bg-danger",
  not_applicable: "bg-info",
  not_assessed: "bg-muted-foreground/40",
};

/** Stacked thin bar with met / partial / not met / N/A / unassessed segments. */
export function StatusCountsBar({
  counts,
  className,
  legend = false,
}: {
  counts: Partial<Record<AssessmentStatus, number>>;
  className?: string;
  legend?: boolean;
}) {
  const total = STATUS_ORDER.reduce((n, s) => n + (counts[s] ?? 0), 0);
  return (
    <div className={className}>
      <div
        className="flex h-1.5 w-full overflow-hidden rounded-full bg-muted"
        role="img"
        aria-label={STATUS_ORDER.map((s) => `${counts[s] ?? 0} ${STATUS_LABEL[s].toLowerCase()}`).join(", ")}
      >
        {total > 0 &&
          STATUS_ORDER.map((s) => {
            const n = counts[s] ?? 0;
            if (!n) return null;
            return (
              <div
                key={s}
                className={SEGMENT_COLOR[s]}
                style={{ width: `${(n / total) * 100}%` }}
                title={`${STATUS_LABEL[s]}: ${n}`}
              />
            );
          })}
      </div>
      {legend && (
        <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 font-mono text-[10px] text-muted-foreground">
          {STATUS_ORDER.map((s) => (
            <span key={s} className="inline-flex items-center gap-1">
              <span className={cn("h-1.5 w-1.5 rounded-full", SEGMENT_COLOR[s])} />
              {STATUS_LABEL[s]} <span className="tabular-nums text-foreground">{counts[s] ?? 0}</span>
            </span>
          ))}
        </div>
      )}
    </div>
  );
}

const CALLOUT_TONES = {
  info: { box: "border-info/30 bg-info/10", icon: "text-info", Icon: Info },
  warning: { box: "border-warning/30 bg-warning/10", icon: "text-warning", Icon: AlertTriangle },
  danger: { box: "border-danger/30 bg-danger/10", icon: "text-danger", Icon: XCircle },
  success: { box: "border-success/30 bg-success/10", icon: "text-success", Icon: CheckCircle2 },
} as const;

export function Callout({
  tone = "info",
  title,
  children,
  className,
}: {
  tone?: keyof typeof CALLOUT_TONES;
  title?: string;
  children?: React.ReactNode;
  className?: string;
}) {
  const t = CALLOUT_TONES[tone];
  return (
    <div role={tone === "danger" ? "alert" : "note"} className={cn("flex gap-3 rounded-xl border p-3 text-sm", t.box, className)}>
      <t.Icon className={cn("mt-0.5 h-4 w-4 shrink-0", t.icon)} />
      <div className="min-w-0">
        {title && <div className="font-medium">{title}</div>}
        {children && <div className={cn("text-muted-foreground", title && "mt-0.5")}>{children}</div>}
      </div>
    </div>
  );
}

/** Accessible on/off switch. */
export function Toggle({
  checked,
  onChange,
  label,
  disabled,
  className,
}: {
  checked: boolean;
  onChange: (v: boolean) => void;
  label: string;
  disabled?: boolean;
  className?: string;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={cn(
        "inline-flex items-center gap-2 text-left text-xs text-muted-foreground transition-colors hover:text-foreground disabled:cursor-not-allowed disabled:opacity-50",
        className
      )}
    >
      <span
        className={cn(
          "relative inline-flex h-4 w-7 shrink-0 items-center rounded-full border transition-colors",
          checked ? "border-primary/60 bg-primary/30" : "border-border bg-muted"
        )}
      >
        <span
          className={cn(
            "absolute h-2.5 w-2.5 rounded-full transition-all",
            checked ? "left-[14px] bg-primary" : "left-[3px] bg-muted-foreground"
          )}
        />
      </span>
      <span>{label}</span>
    </button>
  );
}

export function Eyebrow({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <div className={cn("font-mono text-[10px] uppercase tracking-[0.16em] text-muted-foreground", className)}>{children}</div>
  );
}

export function errorMessage(e: unknown): string {
  return e instanceof Error ? e.message : "Something went wrong";
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString(undefined, { year: "numeric", month: "short", day: "2-digit", hour: "2-digit", minute: "2-digit" });
}

export function formatBytes(n: number | undefined | null): string {
  if (n == null) return "—";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(2)} MB`;
}

/** Formats a (possibly negative) SPRS number with a true minus sign. */
export function formatSprs(n: number): string {
  return n < 0 ? `−${Math.abs(n)}` : String(n);
}

/** Maps SPRS (−203…110) onto a 0–100 ring fill. */
export function sprsToPct(score: number, min = -203, max = 110): number {
  return ((score - min) / (max - min)) * 100;
}
