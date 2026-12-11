import { cn } from "@/lib/utils";

type Tone = "success" | "warning" | "danger" | "info" | "primary" | "neutral";

const TONES: Record<Tone, string> = {
  success: "border-success/30 bg-success/10 text-success",
  warning: "border-warning/30 bg-warning/10 text-warning",
  danger: "border-danger/30 bg-danger/10 text-danger",
  info: "border-info/30 bg-info/10 text-info",
  primary: "border-primary/30 bg-primary/10 text-primary",
  neutral: "border-border bg-muted/60 text-muted-foreground",
};

/** status string -> [tone, label, live] used across documents, mappings, assessments and POA&M items */
const STATUS_MAP: Record<string, [Tone, string, boolean?]> = {
  // documents
  uploaded: ["neutral", "Queued"],
  processing: ["info", "Analyzing", true],
  processed: ["success", "Analyzed"],
  needs_ocr: ["warning", "Needs OCR"],
  failed: ["danger", "Failed"],
  // mappings
  suggested: ["primary", "Suggested"],
  confirmed: ["success", "Confirmed"],
  rejected: ["neutral", "Rejected"],
  // assessment
  met: ["success", "Met"],
  partially_met: ["warning", "Partially met"],
  not_met: ["danger", "Not met"],
  not_applicable: ["info", "N/A"],
  not_assessed: ["neutral", "Not assessed"],
  // confidence
  high: ["success", "High"],
  medium: ["warning", "Medium"],
  low: ["neutral", "Low"],
  // poam
  open: ["danger", "Open"],
  in_progress: ["warning", "In progress", true],
  closed: ["success", "Closed"],
  risk_accepted: ["neutral", "Risk accepted"],
  // doc types
  policy: ["primary", "Policy"],
  procedure: ["info", "Procedure"],
  evidence: ["success", "Evidence"],
  other: ["neutral", "Other"],
  // generic
  completed: ["success", "Completed"],
  running: ["info", "Running", true],
  pending: ["neutral", "Pending"],
};

export function StatusPill({
  status,
  label,
  tone,
  className,
}: {
  status: string;
  label?: string;
  tone?: Tone;
  className?: string;
}) {
  const [mappedTone, mappedLabel, live] = STATUS_MAP[status] ?? ["neutral", status.replace(/_/g, " ")];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2 py-0.5 text-[11px] font-medium",
        TONES[tone ?? mappedTone],
        className
      )}
    >
      <span className={cn("h-1.5 w-1.5 rounded-full bg-current", live && "live-dot")} />
      {label ?? mappedLabel}
    </span>
  );
}
