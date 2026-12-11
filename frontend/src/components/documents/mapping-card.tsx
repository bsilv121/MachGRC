"use client";

import Link from "next/link";
import { Check, FileText, Loader2, Quote, RotateCcw, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { StatusPill } from "@/components/console/status-pill";
import { cn } from "@/lib/utils";
import type { DocumentMapping } from "@/lib/machgrc-types";

export type ReviewAction = "confirm" | "reject" | "reset";

const METHOD_LABEL: Record<string, string> = {
  citation: "cites ID",
  llm: "AI verified",
  lexical: "keyword match",
  manual: "manual",
};

export function MethodTag({ method }: { method: string }) {
  return (
    <span className="rounded border border-border bg-muted/50 px-1.5 py-0.5 font-mono text-[10px] uppercase tracking-wide text-muted-foreground">
      {METHOD_LABEL[method] ?? method}
    </span>
  );
}

export function ScoreBar({ score, className }: { score: number; className?: string }) {
  const pct = Math.max(0, Math.min(100, Math.round(score * 100)));
  const tone = pct >= 80 ? "bg-success" : pct >= 60 ? "bg-primary" : pct >= 40 ? "bg-warning" : "bg-muted-foreground";
  return (
    <div className={cn("flex items-center gap-2", className)} title={`Match score ${pct}%`}>
      <div className="h-1 w-24 overflow-hidden rounded-full bg-muted">
        <div className={cn("h-full rounded-full", tone)} style={{ width: `${pct}%` }} />
      </div>
      <span className="font-mono text-xs tabular-nums text-foreground">{pct}%</span>
    </div>
  );
}

export function MappingCard({
  mapping,
  canReview,
  pending,
  onReview,
  showDocument = false,
}: {
  mapping: DocumentMapping;
  canReview: boolean;
  pending: boolean;
  onReview: (mappingId: string, action: ReviewAction) => void;
  showDocument?: boolean;
}) {
  const m = mapping;
  const excerpt = m.excerpts[0];
  const showConfirm = m.status !== "confirmed";
  const showReject = m.status !== "rejected";
  const showReset = m.status !== "suggested";

  return (
    <div
      className={cn(
        "rounded-xl border bg-card/70 p-4 transition-colors",
        m.status === "suggested" && "border-primary/20",
        m.status === "confirmed" && "border-success/30",
        m.status === "rejected" && "opacity-70"
      )}
    >
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-sm font-semibold text-primary">{m.requirement_code}</span>
            <StatusPill status={m.status} />
            <StatusPill status={m.confidence} label={`${m.confidence} confidence`} />
            <MethodTag method={m.method} />
          </div>
          <div className="mt-1 text-sm font-medium">{m.requirement_title}</div>
          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
            {showDocument && (
              <Link
                href={`/documents/${m.document_id}`}
                className="inline-flex items-center gap-1 text-foreground hover:text-primary"
              >
                <FileText className="h-3 w-3" />
                <span className="max-w-[22rem] truncate">{m.document_title}</span>
              </Link>
            )}
            {showDocument && <span className="font-mono">{m.framework_name}</span>}
            {m.control_title ? (
              <span>
                control: <span className="text-foreground">{m.control_title}</span>
              </span>
            ) : (
              <span>no control linked yet</span>
            )}
          </div>
        </div>
        <ScoreBar score={m.score} />
      </div>

      {m.rationale && <p className="mt-3 text-xs leading-relaxed text-muted-foreground">{m.rationale}</p>}

      {excerpt && (
        <blockquote className="mt-3 rounded-lg border-l-2 border-primary/50 bg-muted/30 px-3 py-2">
          <div className="mb-1 flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
            <Quote className="h-3 w-3" />
            {excerpt.page != null ? `page ${excerpt.page}` : "excerpt"}
          </div>
          <p className="line-clamp-4 whitespace-pre-wrap text-xs italic leading-relaxed text-foreground/90">
            {excerpt.text}
          </p>
        </blockquote>
      )}

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <div className="text-[11px] text-muted-foreground">
          {m.status === "suggested" && "Suggestion only — not evidence until a reviewer confirms it."}
          {m.status === "confirmed" && (m.evidence_id ? "Confirmed — evidence record created on the control." : "Confirmed.")}
          {m.status === "rejected" && "Rejected — will not count toward any control."}
        </div>
        {canReview && (
          <div className="flex items-center gap-1.5">
            {pending && <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" aria-label="Saving" />}
            {showConfirm && (
              <Button size="sm" disabled={pending} onClick={() => onReview(m.id, "confirm")}>
                <Check /> Confirm
              </Button>
            )}
            {showReject && (
              <Button size="sm" variant="outline" disabled={pending} onClick={() => onReview(m.id, "reject")}>
                <X /> Reject
              </Button>
            )}
            {showReset && (
              <Button size="sm" variant="ghost" disabled={pending} onClick={() => onReview(m.id, "reset")}>
                <RotateCcw /> Reset
              </Button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
