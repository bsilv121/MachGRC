"use client";

import { Suspense, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  CalendarClock,
  ClipboardList,
  Download,
  FileCheck2,
  FileSpreadsheet,
  FileText,
  Loader2,
  Plus,
  Save,
  Trash2,
  X,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input, Label, Select } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, PageHeader } from "@/components/console/page-header";
import { ScoreRing } from "@/components/console/score-ring";
import { StatusPill } from "@/components/console/status-pill";
import {
  Callout,
  Eyebrow,
  StatusCountsBar,
  Toggle,
  errorMessage,
  formatBytes,
  formatDateTime,
  formatSprs,
  sprsToPct,
  useCanWrite,
} from "@/components/assessments/shared";
import {
  downloadDeliverable,
  useDeleteDeliverable,
  useDeliverableKinds,
  useDeliverables,
  useFrameworkCatalog,
  useFrameworkScore,
  useGenerateDeliverable,
  usePoam,
  useSystemProfile,
  useUpdatePoamItem,
} from "@/hooks/use-machgrc";
import { useOrgId } from "@/hooks/use-org-id";
import { cn } from "@/lib/utils";
import type {
  Deliverable,
  DeliverableKind,
  FrameworkScore,
  Milestone,
  PoamItem,
  PoamStatus,
} from "@/lib/machgrc-types";

const KIND_LABEL: Record<DeliverableKind, string> = {
  ssp: "SSP",
  poam: "POA&M",
  score_report: "Score report",
};

const KIND_TONE: Record<DeliverableKind, "primary" | "warning" | "info"> = {
  ssp: "primary",
  poam: "warning",
  score_report: "info",
};

const POAM_STATUSES: PoamStatus[] = ["open", "in_progress", "closed", "risk_accepted"];

// ------------------------------------------------------------------ framework summary

function frameworkHeadline(score: FrameworkScore): { ring: number; label: string; sub: string; text: string; tone: "success" | "warning" | "danger" | "primary" } {
  if (score.method === "sprs" && score.sprs) {
    const s = score.sprs;
    return {
      ring: sprsToPct(s.score, s.min_score, s.max_score),
      label: formatSprs(s.score),
      sub: "SPRS",
      text: s.level2_status,
      tone: s.score >= s.conditional_min_score ? "success" : s.score >= 0 ? "warning" : "danger",
    };
  }
  if (score.method === "pass_fail" && score.level1) {
    const l = score.level1;
    return {
      ring: l.all_met ? 100 : (l.practices_met / Math.max(1, l.practices_total)) * 100,
      label: l.all_met ? "Met" : "Not met",
      sub: "Level 1",
      text: l.status,
      tone: l.all_met ? "success" : "danger",
    };
  }
  return {
    ring: score.score_pct,
    label: `${Math.round(score.score_pct)}%`,
    sub: "score",
    text: score.rating,
    tone: score.score_pct >= 90 ? "success" : score.score_pct >= 70 ? "primary" : score.score_pct >= 50 ? "warning" : "danger",
  };
}

function FrameworkSummary({ score, loading, error }: { score: FrameworkScore | undefined; loading: boolean; error: unknown }) {
  if (loading) return <Skeleton className="h-32 w-full rounded-xl" />;
  if (error) return <Callout tone="danger" title="Could not load the framework score">{errorMessage(error)}</Callout>;
  if (!score) return null;
  const h = frameworkHeadline(score);
  return (
    <div className="flex flex-wrap items-center gap-6 rounded-xl border bg-card/70 p-4">
      <ScoreRing value={h.ring} label={h.label} sublabel={h.sub} size={96} stroke={8} tone={h.tone} />
      <div className="min-w-[220px] flex-1 space-y-2">
        <div className="text-sm font-medium">{h.text}</div>
        <div className="flex gap-6 font-mono text-xs text-muted-foreground">
          <span>
            <span className="tabular-nums text-foreground">{Math.round(score.assessed_pct)}%</span> assessed
          </span>
          <span>
            <span className="tabular-nums text-foreground">{score.human_assessed_count}</span> reviewer-assessed
          </span>
          <span>
            <span className="tabular-nums text-foreground">{score.suggested_count}</span> suggested
          </span>
        </div>
        <StatusCountsBar counts={score.counts} legend />
      </div>
      <Button asChild variant="outline" size="sm">
        <Link href={`/assessments/${score.framework.id}`}>Open assessment</Link>
      </Button>
    </div>
  );
}

// ------------------------------------------------------------------ generator cards

function GeneratorCard({
  kind,
  title,
  description,
  icon: Icon,
  orgId,
  frameworkId,
  formats,
  blockedReason,
  notice,
  canWrite,
  showUnassessed,
  includeUnassessed,
  onIncludeUnassessed,
  includeSuggestions,
  onIncludeSuggestions,
  children,
}: {
  kind: DeliverableKind;
  title: string;
  description: string;
  icon: React.ComponentType<{ className?: string }>;
  orgId: string;
  frameworkId: string;
  formats: string[];
  blockedReason?: string;
  /** Advisory warning shown on the card; unlike blockedReason it does not disable generation. */
  notice?: string;
  canWrite: boolean;
  showUnassessed?: boolean;
  includeUnassessed?: boolean;
  onIncludeUnassessed?: (v: boolean) => void;
  includeSuggestions: boolean;
  onIncludeSuggestions: (v: boolean) => void;
  children?: React.ReactNode;
}) {
  const generate = useGenerateDeliverable(orgId);
  const [pickedFormat, setPickedFormat] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const format = formats.includes(pickedFormat) ? pickedFormat : (formats[0] ?? "");
  const disabled = !canWrite || !!blockedReason || !frameworkId || !format || busy;

  const run = async () => {
    setError(null);
    setDone(null);
    setBusy(true);
    try {
      const d = await generate.mutateAsync({
        kind,
        framework_id: frameworkId,
        format,
        include_suggestions: includeSuggestions,
        ...(showUnassessed ? { include_unassessed: !!includeUnassessed } : {}),
      });
      try {
        await downloadDeliverable(orgId, d.id, d.parameters?.filename);
        setDone(`Generated and downloaded ${d.parameters?.filename ?? d.title}`);
      } catch (e) {
        setError(`Generated, but the download failed: ${errorMessage(e)}. Use the Generated files table below.`);
      }
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={cn("flex flex-col rounded-xl border bg-card/70 p-5", blockedReason && "opacity-80")}>
      <div className="flex items-center gap-3">
        <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-primary/30 bg-primary/10">
          <Icon className="h-4 w-4 text-primary" />
        </div>
        <div>
          <Eyebrow>{KIND_LABEL[kind]}</Eyebrow>
          <h3 className="text-sm font-semibold leading-tight">{title}</h3>
        </div>
      </div>
      <p className="mt-3 text-sm text-muted-foreground">{description}</p>

      {blockedReason && (
        <Callout tone="danger" className="mt-3">
          {blockedReason}
        </Callout>
      )}
      {notice && (
        <Callout tone="warning" className="mt-3">
          {notice}
        </Callout>
      )}
      {children}

      <div className="mt-4 space-y-3">
        <div>
          <Label htmlFor={`fmt-${kind}`}>Format</Label>
          <Select
            id={`fmt-${kind}`}
            value={format}
            onChange={(e) => setPickedFormat(e.target.value)}
            disabled={formats.length === 0 || busy}
          >
            {formats.length === 0 && <option value="">Loading formats…</option>}
            {formats.map((f) => (
              <option key={f} value={f}>
                {f.toUpperCase()}
              </option>
            ))}
          </Select>
        </div>
        <Toggle checked={includeSuggestions} onChange={onIncludeSuggestions} label="Include evidence-based suggestions" disabled={busy} />
        {showUnassessed && onIncludeUnassessed && (
          <Toggle
            checked={!!includeUnassessed}
            onChange={onIncludeUnassessed}
            label="Include unassessed requirements"
            disabled={busy}
          />
        )}
        {includeSuggestions && (
          <p className="text-[11px] text-warning">Suggested statuses are not reviewer decisions; the file will be marked provisional.</p>
        )}
      </div>

      <div className="mt-auto space-y-2 pt-4">
        <Button className="w-full" onClick={run} disabled={disabled}>
          {busy ? <Loader2 className="animate-spin" /> : <Download />}
          {busy ? "Generating…" : "Generate & download"}
        </Button>
        {!canWrite && <p className="text-[11px] text-muted-foreground">Your role cannot generate results.</p>}
        {error && (
          <div role="alert" className="flex items-start gap-2 text-xs text-danger">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" /> {error}
          </div>
        )}
        {done && !error && <div className="font-mono text-xs text-success">{done}</div>}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ POA&M table

function PoamRow({ item, orgId, showEligibility, canWrite }: { item: PoamItem; orgId: string; showEligibility: boolean; canWrite: boolean }) {
  const update = useUpdatePoamItem(orgId);
  const [party, setParty] = useState(item.responsible_party ?? "");
  const [due, setDue] = useState((item.scheduled_completion ?? "").slice(0, 10));
  const [status, setStatus] = useState<PoamStatus>(item.status);
  const [milestones, setMilestones] = useState<Milestone[]>(item.milestones ?? []);
  const [showMilestones, setShowMilestones] = useState(false);
  const [saved, setSaved] = useState(false);

  const patchMilestone = (i: number, patch: Partial<Milestone>) => {
    setSaved(false);
    setMilestones((ms) => ms.map((m, idx) => (idx === i ? { ...m, ...patch } : m)));
  };

  const save = () => {
    setSaved(false);
    update.mutate(
      {
        itemId: item.id,
        data: {
          responsible_party: party,
          scheduled_completion: due || null,
          status,
          milestones: milestones.filter((m) => m.description.trim()),
        },
      },
      { onSuccess: () => setSaved(true) }
    );
  };

  const done = milestones.filter((m) => m.done).length;
  const mark = () => setSaved(false);

  return (
    <>
      <tr className="border-t align-top hover:bg-muted/20">
        <td className="px-3 py-2 font-mono text-xs tabular-nums text-muted-foreground">{item.item_number}</td>
        <td className="px-3 py-2">
          <div className="font-mono text-xs text-primary">{item.requirement_code ?? "—"}</div>
          <div className="max-w-[260px] text-xs text-muted-foreground">{item.requirement_title}</div>
          {item.requirement_status && (
            <div className="mt-1">
              <StatusPill status={item.requirement_status} />
            </div>
          )}
        </td>
        <td className="max-w-[260px] px-3 py-2 text-xs text-muted-foreground">{item.weakness ?? "—"}</td>
        <td className="px-3 py-2 font-mono text-xs tabular-nums">{item.point_value ?? "—"}</td>
        {showEligibility && (
          <td className="px-3 py-2">
            {item.poam_eligible == null ? (
              <span className="text-xs text-muted-foreground">—</span>
            ) : item.poam_eligible ? (
              <StatusPill status="met" label="Eligible" />
            ) : (
              <StatusPill status="not_met" label="Not eligible" />
            )}
          </td>
        )}
        <td className="px-3 py-2">
          <Input
            aria-label={`Responsible party for item ${item.item_number}`}
            className="h-8 w-40 text-xs"
            value={party}
            onChange={(e) => {
              mark();
              setParty(e.target.value);
            }}
            disabled={!canWrite}
          />
        </td>
        <td className="px-3 py-2">
          <Input
            type="date"
            aria-label={`Scheduled completion for item ${item.item_number}`}
            className="h-8 w-36 font-mono text-xs"
            value={due}
            onChange={(e) => {
              mark();
              setDue(e.target.value);
            }}
            disabled={!canWrite}
          />
        </td>
        <td className="px-3 py-2">
          <Select
            aria-label={`Status for item ${item.item_number}`}
            className="h-8 w-36 text-xs"
            value={status}
            onChange={(e) => {
              mark();
              setStatus(e.target.value as PoamStatus);
            }}
            disabled={!canWrite}
          >
            {POAM_STATUSES.map((s) => (
              <option key={s} value={s}>
                {s.replace("_", " ")}
              </option>
            ))}
          </Select>
        </td>
        <td className="px-3 py-2">
          <Button variant="outline" size="sm" onClick={() => setShowMilestones((v) => !v)} aria-expanded={showMilestones}>
            <CalendarClock /> {done}/{milestones.length}
          </Button>
        </td>
        <td className="px-3 py-2">
          <div className="flex items-center gap-2">
            <Button size="sm" onClick={save} disabled={!canWrite || update.isPending} aria-label={`Save item ${item.item_number}`}>
              {update.isPending ? <Loader2 className="animate-spin" /> : <Save />} Save
            </Button>
            {saved && !update.isPending && !update.error && <span className="font-mono text-[11px] text-success">saved</span>}
          </div>
          {update.error && <div className="mt-1 max-w-[160px] text-[11px] text-danger">{errorMessage(update.error)}</div>}
        </td>
      </tr>
      {showMilestones && (
        <tr className="bg-background/40">
          <td />
          <td colSpan={showEligibility ? 9 : 8} className="px-3 py-3">
            <Eyebrow className="mb-2">milestones</Eyebrow>
            {milestones.length === 0 && <div className="mb-2 text-xs text-muted-foreground">No milestones yet.</div>}
            <ul className="space-y-2">
              {milestones.map((m, i) => (
                <li key={i} className="flex flex-wrap items-center gap-2">
                  <input
                    type="checkbox"
                    aria-label={`Milestone ${i + 1} done`}
                    className="h-4 w-4 accent-[var(--primary)]"
                    checked={m.done}
                    onChange={(e) => patchMilestone(i, { done: e.target.checked })}
                    disabled={!canWrite}
                  />
                  <Input
                    aria-label={`Milestone ${i + 1} description`}
                    className={cn("h-8 min-w-[240px] flex-1 text-xs", m.done && "text-muted-foreground line-through")}
                    value={m.description}
                    placeholder="Milestone description"
                    onChange={(e) => patchMilestone(i, { description: e.target.value })}
                    disabled={!canWrite}
                  />
                  <Input
                    type="date"
                    aria-label={`Milestone ${i + 1} due date`}
                    className="h-8 w-36 font-mono text-xs"
                    value={(m.due_date ?? "").slice(0, 10)}
                    onChange={(e) => patchMilestone(i, { due_date: e.target.value || null })}
                    disabled={!canWrite}
                  />
                  {canWrite && (
                    <Button
                      variant="ghost"
                      size="icon"
                      className="h-8 w-8"
                      aria-label={`Remove milestone ${i + 1}`}
                      onClick={() => {
                        mark();
                        setMilestones((ms) => ms.filter((_, idx) => idx !== i));
                      }}
                    >
                      <X />
                    </Button>
                  )}
                </li>
              ))}
            </ul>
            {canWrite && (
              <Button
                variant="ghost"
                size="sm"
                className="mt-2"
                onClick={() => {
                  mark();
                  setMilestones((ms) => [...ms, { description: "", due_date: null, done: false }]);
                }}
              >
                <Plus /> Add milestone
              </Button>
            )}
            <p className="mt-1 text-[11px] text-muted-foreground">Milestone changes are stored when you press Save on the row.</p>
          </td>
        </tr>
      )}
    </>
  );
}

function PoamPanel({
  orgId,
  frameworkId,
  isL1,
  isL2,
  includeSuggestions,
  includeUnassessed,
  canWrite,
}: {
  orgId: string;
  frameworkId: string;
  isL1: boolean;
  isL2: boolean;
  includeSuggestions: boolean;
  includeUnassessed: boolean;
  canWrite: boolean;
}) {
  const poam = usePoam(orgId, frameworkId, { includeSuggestions, includeUnassessed });
  const items = poam.data?.items ?? [];

  return (
    <section className="rounded-xl border bg-card/70">
      <div className="flex items-center justify-between gap-3 border-b px-4 py-3">
        <div>
          <Eyebrow>plan of action &amp; milestones</Eyebrow>
          <h2 className="text-base font-semibold">POA&amp;M items</h2>
        </div>
        <span className="font-mono text-xs text-muted-foreground">{items.length} items</span>
      </div>
      {!frameworkId ? (
        <div className="p-4 text-sm text-muted-foreground">Select a framework to see its POA&amp;M items.</div>
      ) : poam.isLoading ? (
        <div className="space-y-2 p-4">
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
        </div>
      ) : poam.error ? (
        <div className="p-4">
          <Callout tone="warning" title="No POA&M available">
            {errorMessage(poam.error)}
          </Callout>
        </div>
      ) : items.length === 0 ? (
        <div className="p-4">
          <EmptyState icon={ClipboardList} title="No POA&M items" description="There are no open gaps to track for this framework." />
        </div>
      ) : (
        <>
        {(isL1 || items.some((i) => i.poam_eligible === false)) && (
          <div className="border-b p-4">
            <Callout tone="warning" title="Some items are not eligible for a POA&amp;M">
              {isL1
                ? "CMMC Level 1 allows no POA&M, so these items cannot defer a requirement. They are tracked for internal planning only."
                : "Items marked Not eligible cannot be relied on to secure a conditional Level 2 status. They are tracked here for planning."}
            </Callout>
          </div>
        )}
        <div className="overflow-x-auto">
          <table className="w-full min-w-[1100px] text-left text-sm">
            <thead>
              <tr className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                <th className="px-3 py-2 font-medium">#</th>
                <th className="px-3 py-2 font-medium">Requirement</th>
                <th className="px-3 py-2 font-medium">Weakness</th>
                <th className="px-3 py-2 font-medium">Pts</th>
                {(isL1 || isL2) && <th className="px-3 py-2 font-medium">POA&amp;M eligibility</th>}
                <th className="px-3 py-2 font-medium">Responsible</th>
                <th className="px-3 py-2 font-medium">Scheduled completion</th>
                <th className="px-3 py-2 font-medium">Status</th>
                <th className="px-3 py-2 font-medium">Milestones</th>
                <th className="px-3 py-2 font-medium" />
              </tr>
            </thead>
            <tbody>
              {items.map((it) => (
                <PoamRow key={it.id} item={it} orgId={orgId} showEligibility={isL1 || isL2} canWrite={canWrite} />
              ))}
            </tbody>
          </table>
        </div>
        </>
      )}
    </section>
  );
}

// ------------------------------------------------------------------ history

function HistoryRow({ d, orgId, canWrite }: { d: Deliverable; orgId: string; canWrite: boolean }) {
  const del = useDeleteDeliverable(orgId);
  const [confirm, setConfirm] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const p = d.parameters;

  const download = async () => {
    setError(null);
    setDownloading(true);
    try {
      await downloadDeliverable(orgId, d.id, p?.filename);
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setDownloading(false);
    }
  };

  const headline = p?.headline ?? (p?.sprs != null ? `SPRS ${formatSprs(p.sprs)}` : p?.score_pct != null ? `${p.score_pct.toFixed(1)}%` : "—");

  return (
    <tr className="border-t align-top hover:bg-muted/20">
      <td className="px-3 py-2">
        <div className="max-w-[300px] truncate text-sm" title={d.title}>
          {d.title}
        </div>
        {p?.framework_name && <div className="text-[11px] text-muted-foreground">{p.framework_name}</div>}
      </td>
      <td className="px-3 py-2">
        <StatusPill status={d.report_type} label={KIND_LABEL[d.report_type] ?? d.report_type} tone={KIND_TONE[d.report_type] ?? "neutral"} />
      </td>
      <td className="px-3 py-2 font-mono text-xs uppercase">{d.format}</td>
      <td className="px-3 py-2 font-mono text-xs tabular-nums text-muted-foreground">{formatBytes(p?.size_bytes)}</td>
      <td className="max-w-[220px] px-3 py-2 text-xs">
        <span className="font-mono">{headline}</span>
        {p?.include_suggestions && <span className="ml-2 text-[10px] uppercase text-warning">provisional</span>}
      </td>
      <td className="px-3 py-2 font-mono text-xs text-muted-foreground">{formatDateTime(d.generated_at ?? d.created_at)}</td>
      <td className="px-3 py-2">
        {confirm ? (
          <div className="flex items-center gap-1.5">
            <span className="text-xs text-muted-foreground">Delete?</span>
            <Button
              size="sm"
              variant="destructive"
              disabled={del.isPending}
              onClick={() => del.mutate(d.id, { onSettled: () => setConfirm(false) })}
            >
              {del.isPending && <Loader2 className="animate-spin" />} Delete
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setConfirm(false)}>
              Cancel
            </Button>
          </div>
        ) : (
          <div className="flex items-center gap-1.5">
            <Button size="sm" variant="outline" onClick={download} disabled={downloading} aria-label={`Download ${d.title}`}>
              {downloading ? <Loader2 className="animate-spin" /> : <Download />} Download
            </Button>
            {canWrite && (
              <Button size="icon" variant="ghost" className="h-8 w-8" onClick={() => setConfirm(true)} aria-label={`Delete ${d.title}`}>
                <Trash2 className="text-danger" />
              </Button>
            )}
          </div>
        )}
        {(error || del.error) && <div className="mt-1 text-[11px] text-danger">{error ?? errorMessage(del.error)}</div>}
      </td>
    </tr>
  );
}

function HistoryPanel({ orgId, canWrite }: { orgId: string; canWrite: boolean }) {
  const list = useDeliverables(orgId);
  const items = list.data?.items ?? [];
  return (
    <section className="rounded-xl border bg-card/70">
      <div className="flex items-center justify-between gap-3 border-b px-4 py-3">
        <div>
          <Eyebrow>history</Eyebrow>
          <h2 className="text-base font-semibold">Generated files</h2>
        </div>
        <span className="font-mono text-xs text-muted-foreground">{list.data?.total ?? 0} files</span>
      </div>
      {list.isLoading ? (
        <div className="space-y-2 p-4">
          <Skeleton className="h-10 w-full" />
          <Skeleton className="h-10 w-full" />
        </div>
      ) : list.error ? (
        <div className="p-4">
          <Callout tone="danger" title="Could not load generated files">
            {errorMessage(list.error)}
          </Callout>
        </div>
      ) : items.length === 0 ? (
        <div className="p-4">
          <EmptyState icon={FileText} title="Nothing generated yet" description="Generated SSPs, POA&Ms and score reports will appear here." />
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[860px] text-left text-sm">
            <thead>
              <tr className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                <th className="px-3 py-2 font-medium">Title</th>
                <th className="px-3 py-2 font-medium">Kind</th>
                <th className="px-3 py-2 font-medium">Format</th>
                <th className="px-3 py-2 font-medium">Size</th>
                <th className="px-3 py-2 font-medium">Headline / score</th>
                <th className="px-3 py-2 font-medium">Generated</th>
                <th className="px-3 py-2 font-medium" />
              </tr>
            </thead>
            <tbody>
              {items.map((d) => (
                <HistoryRow key={d.id} d={d} orgId={orgId} canWrite={canWrite} />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

// ------------------------------------------------------------------ page

function DeliverablesContent() {
  const orgId = useOrgId();
  const canWrite = useCanWrite();
  const searchParams = useSearchParams();
  const requested = searchParams?.get("framework") ?? "";

  const catalog = useFrameworkCatalog(orgId);
  const kinds = useDeliverableKinds(orgId);
  const profile = useSystemProfile(orgId);

  const [picked, setPicked] = useState("");
  const [sspSuggestions, setSspSuggestions] = useState(false);
  const [poamSuggestions, setPoamSuggestions] = useState(false);
  const [poamUnassessed, setPoamUnassessed] = useState(false);
  const [reportSuggestions, setReportSuggestions] = useState(false);

  const selected = useMemo(() => (catalog.data ?? []).filter((f) => f.selected), [catalog.data]);
  const frameworkId = selected.some((f) => f.id === picked)
    ? picked
    : selected.some((f) => f.id === requested)
      ? requested
      : (selected[0]?.id ?? "");
  const framework = selected.find((f) => f.id === frameworkId);

  const score = useFrameworkScore(orgId, frameworkId, false);

  const name = framework?.name ?? "";
  const isL1 = name.startsWith("CMMC 2.0 Level 1");
  const isL2 = name.startsWith("CMMC 2.0 Level 2");
  const sprs = score.data?.sprs;

  const formatsFor = (k: DeliverableKind) => kinds.data?.find((x) => x.kind === k)?.formats ?? [];
  const profileMissing = !profile.isLoading && (!!profile.error || !profile.data?.system_name);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="results"
        title="Results"
        description="Generate the SSP, POA&M and score report for a selected framework and export them to a file. Each export reflects the current assessment; unassessed requirements are treated as not met."
      />

      {catalog.isLoading || !orgId ? (
        <Skeleton className="h-40 w-full rounded-xl" />
      ) : catalog.error ? (
        <Callout tone="danger" title="Could not load frameworks">
          {errorMessage(catalog.error)}
        </Callout>
      ) : selected.length === 0 ? (
        <EmptyState
          icon={FileCheck2}
          title="No frameworks selected"
          description="Select at least one framework and assess its requirements before generating results."
          action={
            <Button asChild size="sm">
              <Link href="/assessments">Choose frameworks</Link>
            </Button>
          }
        />
      ) : (
        <>
          <div className="space-y-3 rounded-xl border bg-card/70 p-4">
            <div className="max-w-md">
              <Label htmlFor="framework-select">Framework</Label>
              <Select id="framework-select" value={frameworkId} onChange={(e) => setPicked(e.target.value)}>
                {selected.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.name} · {/^\d/.test(f.version) ? "v" : ""}{f.version}
                  </option>
                ))}
              </Select>
            </div>
            <FrameworkSummary score={score.data} loading={score.isLoading} error={score.error} />
          </div>

          {kinds.error && (
            <Callout tone="warning" title="Could not load export formats">
              {errorMessage(kinds.error)}
            </Callout>
          )}

          <div className="grid gap-4 lg:grid-cols-3">
            <GeneratorCard
              kind="ssp"
              title="System Security Plan"
              description="Describes the system boundary, environment, roles and how each requirement is implemented, drawn from the system profile and implementation statements."
              icon={FileText}
              orgId={orgId}
              frameworkId={frameworkId}
              formats={formatsFor("ssp")}
              canWrite={canWrite}
              includeSuggestions={sspSuggestions}
              onIncludeSuggestions={setSspSuggestions}
            >
              {profileMissing && (
                <Callout tone="warning" className="mt-3" title="No system profile">
                  The SSP prints the system profile.{" "}
                  <Link href="/system-profile" className="text-primary hover:underline">
                    Complete the system profile
                  </Link>{" "}
                  first.
                </Callout>
              )}
            </GeneratorCard>

            <GeneratorCard
              kind="poam"
              title="Plan of Action & Milestones"
              description="Tracks every open gap with weakness, responsible party, scheduled completion and milestones. Items are synced from current gaps."
              icon={FileSpreadsheet}
              orgId={orgId}
              frameworkId={frameworkId}
              formats={formatsFor("poam")}
              notice={
                isL1
                  ? "CMMC Level 1 does not allow a POA&M — every practice must be met. You can still generate one for internal tracking; all items are marked not eligible."
                  : undefined
              }
              canWrite={canWrite}
              showUnassessed
              includeUnassessed={poamUnassessed}
              onIncludeUnassessed={setPoamUnassessed}
              includeSuggestions={poamSuggestions}
              onIncludeSuggestions={setPoamSuggestions}
            >
              {isL2 && (
                <div className="mt-3 space-y-2 rounded-lg border bg-background/40 p-3 text-xs">
                  <div className="flex flex-wrap items-center gap-2">
                    <Eyebrow>level 2 status</Eyebrow>
                    {sprs ? (
                      <StatusPill
                        status={sprs.level2_tier}
                        tone={sprs.level2_tier === "final" ? "success" : sprs.level2_tier === "conditional" ? "warning" : "danger"}
                        label={sprs.level2_tier.replace("_", " ")}
                      />
                    ) : (
                      <span className="font-mono text-muted-foreground">{score.isLoading ? "loading…" : "unavailable"}</span>
                    )}
                    {sprs && <span className="font-mono text-muted-foreground">SPRS {formatSprs(sprs.score)}</span>}
                  </div>
                  <ul className="list-disc space-y-0.5 pl-4 text-muted-foreground">
                    <li>
                      Conditional status needs a score ≥ <span className="font-mono text-foreground">{sprs?.conditional_min_score ?? 88}</span>
                    </li>
                    <li>
                      Only 1-point items may be on the POA&amp;M, except <span className="font-mono">SC.L2-3.13.11</span> when only partially met
                    </li>
                    <li>
                      Never allowed: <span className="font-mono">AC.L2-3.1.20, AC.L2-3.1.22, PE.L2-3.10.3/4/5, CA.L2-3.12.4</span>
                    </li>
                  </ul>
                  {sprs && !sprs.poam_allowed && (
                    <div className="text-danger">A POA&amp;M cannot currently secure conditional status — see blockers in the assessment. You can still generate one for planning; ineligible items are flagged.</div>
                  )}
                </div>
              )}
            </GeneratorCard>

            <GeneratorCard
              kind="score_report"
              title="Score Report"
              description="Headline score, per-domain breakdown, gaps and caveats. SPRS for CMMC Level 2, pass/fail for Level 1, weighted percentage for other frameworks."
              icon={ClipboardList}
              orgId={orgId}
              frameworkId={frameworkId}
              formats={formatsFor("score_report")}
              canWrite={canWrite}
              includeSuggestions={reportSuggestions}
              onIncludeSuggestions={setReportSuggestions}
            />
          </div>

          <PoamPanel
            orgId={orgId}
            frameworkId={frameworkId}
            isL1={isL1}
            isL2={isL2}
            includeSuggestions={poamSuggestions}
            includeUnassessed={poamUnassessed}
            canWrite={canWrite}
          />
        </>
      )}

      {orgId && <HistoryPanel orgId={orgId} canWrite={canWrite} />}
    </div>
  );
}

export default function DeliverablesPage() {
  return (
    <Suspense fallback={<Skeleton className="h-64 w-full rounded-xl" />}>
      <DeliverablesContent />
    </Suspense>
  );
}
