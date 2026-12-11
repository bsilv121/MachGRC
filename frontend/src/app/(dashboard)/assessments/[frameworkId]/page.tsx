"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  ChevronDown,
  ChevronRight,
  FileText,
  FileCheck2,
  Link2,
  Loader2,
  Search,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input, Label, Select, Textarea } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, PageHeader } from "@/components/console/page-header";
import { ScoreRing } from "@/components/console/score-ring";
import { StatCard } from "@/components/console/stat-card";
import { StatusPill } from "@/components/console/status-pill";
import {
  Callout,
  Eyebrow,
  STATUS_LABEL,
  STATUS_ORDER,
  StatusCountsBar,
  Toggle,
  errorMessage,
  formatSprs,
  sprsToPct,
  useCanWrite,
} from "@/components/assessments/shared";
import { useAcceptSuggestions, useAssessment, useUpdateRequirement } from "@/hooks/use-machgrc";
import { useOrgId } from "@/hooks/use-org-id";
import { cn } from "@/lib/utils";
import type {
  AssessmentDomain,
  AssessmentRequirement,
  AssessmentStatus,
  DomainScore,
  FrameworkScore,
  LinkedDocument,
} from "@/lib/machgrc-types";

const GAP_STATUSES: AssessmentStatus[] = ["not_met", "partially_met", "not_assessed"];
const SELECT_ORDER: AssessmentStatus[] = ["not_assessed", "met", "partially_met", "not_met", "not_applicable"];

// ------------------------------------------------------------------ score panel

function scoreTone(pct: number): "success" | "primary" | "warning" | "danger" {
  return pct >= 90 ? "success" : pct >= 70 ? "primary" : pct >= 50 ? "warning" : "danger";
}

function ScorePanel({ score }: { score: FrameworkScore }) {
  const { sprs, level1 } = score;
  let ring = score.score_pct;
  let label: string = `${Math.round(score.score_pct)}%`;
  let sub = "score";
  let tone: "success" | "primary" | "warning" | "danger" = scoreTone(score.score_pct);

  if (score.method === "sprs" && sprs) {
    ring = sprsToPct(sprs.score, sprs.min_score, sprs.max_score);
    label = formatSprs(sprs.score);
    sub = "SPRS";
    tone = sprs.score >= sprs.conditional_min_score ? "success" : sprs.score >= 0 ? "warning" : "danger";
  } else if (score.method === "pass_fail" && level1) {
    ring = level1.all_met ? 100 : (level1.practices_met / Math.max(1, level1.practices_total)) * 100;
    label = level1.all_met ? "Met" : "Not met";
    sub = "Level 1";
    tone = level1.all_met ? "success" : "danger";
  }

  return (
    <div className="rounded-xl border bg-card/70 p-5">
      <div className="flex flex-wrap items-start gap-6">
        <ScoreRing value={ring} label={label} sublabel={sub} size={148} tone={tone} />
        <div className="min-w-[260px] flex-1 space-y-3">
          {score.method === "sprs" && sprs && (
            <>
              <div>
                <Eyebrow>sprs score · dod assessment methodology</Eyebrow>
                <div className="mt-1 flex items-baseline gap-2">
                  <span className="font-mono text-4xl font-semibold tabular-nums">{formatSprs(sprs.score)}</span>
                  <span className="font-mono text-xs text-muted-foreground">
                    / {sprs.max_score} · min {formatSprs(sprs.min_score)}
                  </span>
                </div>
                <div className="mt-1 text-sm">{sprs.level2_status}</div>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <StatusPill
                  status={sprs.level2_tier}
                  tone={sprs.level2_tier === "final" ? "success" : sprs.level2_tier === "conditional" ? "warning" : "danger"}
                  label={`Level 2 · ${sprs.level2_tier.replace("_", " ")}`}
                />
                <StatusPill
                  status={sprs.ssp_in_place ? "met" : "not_met"}
                  label={sprs.ssp_in_place ? "SSP in place (3.12.4)" : "SSP not in place (3.12.4)"}
                />
                <StatusPill
                  status={sprs.poam_allowed ? "met" : "not_met"}
                  label={sprs.poam_allowed ? "POA&M permitted" : "POA&M blocked"}
                />
                {!sprs.scoreable && <StatusPill status="not_assessed" label="Not scoreable yet" />}
              </div>
              {sprs.poam_blockers.length > 0 && (
                <div>
                  <Eyebrow className="mb-1">poa&amp;m blockers</Eyebrow>
                  <ul className="space-y-1">
                    {sprs.poam_blockers.map((b) => (
                      <li key={b.code} className="flex flex-wrap items-baseline gap-x-2 text-xs">
                        <span className="font-mono text-primary">{b.code}</span>
                        <span className="text-muted-foreground">{b.reason}</span>
                        {b.point_value != null && <span className="font-mono text-warning">{b.point_value} pt</span>}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
              {sprs.note && <p className="text-xs text-muted-foreground">{sprs.note}</p>}
              {sprs.deductions.length > 0 && (
                <details className="group text-xs">
                  <summary className="cursor-pointer font-mono uppercase tracking-wider text-muted-foreground hover:text-foreground">
                    {sprs.deductions.length} deductions · −{sprs.total_deducted} pts
                  </summary>
                  <ul className="mt-2 max-h-48 space-y-1 overflow-y-auto pr-2">
                    {sprs.deductions.map((d) => (
                      <li key={d.code} className="flex items-baseline gap-2">
                        <span className="w-28 shrink-0 font-mono text-primary">{d.code}</span>
                        <span className="min-w-0 flex-1 truncate text-muted-foreground" title={d.title}>
                          {d.title}
                        </span>
                        <span className="font-mono text-danger">−{d.deduction}</span>
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </>
          )}

          {score.method === "pass_fail" && level1 && (
            <>
              <div>
                <Eyebrow>cmmc level 1 · far 52.204-21</Eyebrow>
                <div className="mt-1 text-lg font-semibold">{level1.status}</div>
                <div className="font-mono text-xs text-muted-foreground">
                  {level1.practices_met}/{level1.practices_total} practices met — all 17 required, no POA&amp;M allowed
                </div>
              </div>
              {level1.unmet.length > 0 && (
                <div>
                  <Eyebrow className="mb-1">unmet practices</Eyebrow>
                  <ul className="max-h-48 space-y-1 overflow-y-auto pr-2">
                    {level1.unmet.map((u) => (
                      <li key={u.code} className="flex items-baseline gap-2 text-xs">
                        <span className="w-24 shrink-0 font-mono text-primary">{u.code}</span>
                        <span className="min-w-0 flex-1 truncate text-muted-foreground" title={u.title}>
                          {u.title}
                        </span>
                        <StatusPill status={u.status} />
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </>
          )}

          {score.method === "weighted" && (
            <div>
              <Eyebrow>weighted compliance score</Eyebrow>
              <div className="mt-1 flex items-baseline gap-3">
                <span className="font-mono text-4xl font-semibold tabular-nums">{score.score_pct.toFixed(1)}%</span>
                <StatusPill
                  status={score.rating}
                  tone={tone === "primary" ? "info" : tone}
                  label={score.rating}
                />
              </div>
              <div className="mt-1 font-mono text-xs text-muted-foreground">
                {score.applicable_requirements} applicable of {score.total_requirements} requirements
              </div>
            </div>
          )}

          <div className="grid grid-cols-3 gap-3 border-t pt-3">
            <div>
              <div className="font-mono text-sm tabular-nums">{Math.round(score.assessed_pct)}%</div>
              <Eyebrow>assessed</Eyebrow>
            </div>
            <div>
              <div className="font-mono text-sm tabular-nums">{score.human_assessed_count}</div>
              <Eyebrow>reviewer-assessed</Eyebrow>
            </div>
            <div>
              <div className="font-mono text-sm tabular-nums">{score.suggested_count}</div>
              <Eyebrow>suggested</Eyebrow>
            </div>
          </div>
        </div>

        <div className="w-full min-w-[260px] flex-1 lg:w-auto">
          <Eyebrow className="mb-2">domain scores</Eyebrow>
          {score.domain_scores.length === 0 ? (
            <div className="text-xs text-muted-foreground">No domain breakdown.</div>
          ) : (
            <ul className="max-h-64 space-y-1.5 overflow-y-auto pr-2">
              {score.domain_scores.map((d) => (
                <li key={d.code} className="flex items-center gap-2 text-xs" title={`${d.code} — ${d.name}`}>
                  <span className="w-14 shrink-0 font-mono text-primary">{d.code}</span>
                  <div className="h-1.5 min-w-0 flex-1 overflow-hidden rounded-full bg-muted">
                    <div
                      className={cn(
                        "h-full rounded-full",
                        d.score_pct >= 90 ? "bg-success" : d.score_pct >= 70 ? "bg-primary" : d.score_pct >= 50 ? "bg-warning" : "bg-danger"
                      )}
                      style={{ width: `${Math.max(0, Math.min(100, d.score_pct))}%` }}
                    />
                  </div>
                  <span className="w-10 shrink-0 text-right font-mono tabular-nums">{Math.round(d.score_pct)}%</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ requirement row

function DocLink({ doc, suggested }: { doc: LinkedDocument; suggested?: boolean }) {
  return (
    <li className={cn("rounded-lg border bg-background/40 p-2.5 text-xs", suggested && "border-dashed")}>
      <div className="flex flex-wrap items-center gap-2">
        <FileText className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
        <Link href={`/documents/${doc.document_id}`} className="min-w-0 truncate font-medium text-primary hover:underline">
          {doc.title}
        </Link>
        <StatusPill status={doc.doc_type} />
        {doc.page != null && <span className="font-mono text-muted-foreground">p.{doc.page}</span>}
        <span className="font-mono text-muted-foreground">{Math.round(doc.score * 100)}% match</span>
        {suggested && <span className="font-mono text-[10px] uppercase tracking-wider text-warning">suggested — not yet evidence</span>}
      </div>
      {doc.excerpt && (
        <blockquote className="mt-2 border-l-2 border-primary/40 pl-3 italic text-muted-foreground">“{doc.excerpt}”</blockquote>
      )}
    </li>
  );
}

function RequirementRow({
  req,
  orgId,
  frameworkId,
  canWrite,
}: {
  req: AssessmentRequirement;
  orgId: string;
  frameworkId: string;
  canWrite: boolean;
}) {
  const update = useUpdateRequirement(orgId, frameworkId);
  const [open, setOpen] = useState(false);
  const [statement, setStatement] = useState(req.implementation_statement ?? "");
  const [role, setRole] = useState(req.responsible_role ?? "");
  const [notes, setNotes] = useState(req.notes ?? "");
  const [saved, setSaved] = useState(false);

  const dirty =
    statement !== (req.implementation_statement ?? "") || role !== (req.responsible_role ?? "") || notes !== (req.notes ?? "");

  const meta = req.meta;
  const poamProhibited = meta.poam_prohibited === true;
  const nistId = typeof meta.nist_id === "string" ? meta.nist_id : null;
  const partialDeduction = typeof meta.partial_deduction === "number" ? meta.partial_deduction : null;

  const suggestedChip = req.suggested_status && req.status === "not_assessed";

  const setStatus = (status: AssessmentStatus) => {
    setSaved(false);
    update.mutate({ requirementId: req.requirement_id, data: { status } });
  };

  const saveDetails = () => {
    setSaved(false);
    update.mutate(
      { requirementId: req.requirement_id, data: { implementation_statement: statement, responsible_role: role, notes } },
      { onSuccess: () => setSaved(true) }
    );
  };

  const evidenceTotal = Math.max(req.evidence_count, req.confirmed_documents.length);

  return (
    <div className="border-t first:border-t-0">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-2.5 hover:bg-muted/20">
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          aria-expanded={open}
          aria-label={`${open ? "Collapse" : "Expand"} ${req.code}`}
          className="text-muted-foreground hover:text-foreground"
        >
          {open ? <ChevronDown className="h-4 w-4" /> : <ChevronRight className="h-4 w-4" />}
        </button>
        <span className="w-28 shrink-0 font-mono text-xs font-medium text-primary">{req.code}</span>
        <button type="button" onClick={() => setOpen((v) => !v)} className="min-w-[200px] flex-1 truncate text-left text-sm" title={req.title}>
          {req.title}
        </button>
        <div className="flex flex-wrap items-center gap-1.5">
          {req.point_value != null && req.point_value > 0 && (
            <span className="rounded border bg-muted/60 px-1.5 py-0.5 font-mono text-[10px] tabular-nums text-muted-foreground" title="DoD Assessment Methodology point value">
              {req.point_value} pt
            </span>
          )}
          <StatusPill
            status={req.effective_status}
            label={req.status_source === "suggested" ? `${STATUS_LABEL[req.effective_status]} (suggested)` : undefined}
          />
          {suggestedChip && req.suggested_status && (
            <span className="inline-flex items-center gap-1 rounded-full border border-dashed border-primary/40 bg-primary/10 px-2 py-0.5 text-[11px] text-primary">
              <Sparkles className="h-3 w-3" /> suggested: {STATUS_LABEL[req.suggested_status]}
            </span>
          )}
          <span
            className={cn(
              "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 font-mono text-[11px] tabular-nums",
              evidenceTotal > 0 ? "border-success/30 text-success" : "text-muted-foreground"
            )}
            title="Confirmed evidence"
          >
            <FileCheck2 className="h-3 w-3" /> {evidenceTotal}
          </span>
        </div>
        <div className="flex items-center gap-1.5">
          <Select
            aria-label={`Status for ${req.code}`}
            className="h-8 w-[150px] text-xs"
            value={req.status}
            disabled={!canWrite || update.isPending}
            onChange={(e) => setStatus(e.target.value as AssessmentStatus)}
          >
            {SELECT_ORDER.map((s) => (
              <option key={s} value={s}>
                {STATUS_LABEL[s]}
              </option>
            ))}
          </Select>
          {update.isPending && <Loader2 className="h-3.5 w-3.5 animate-spin text-muted-foreground" aria-label="Saving" />}
        </div>
      </div>

      {update.error && (
        <div role="alert" className="mx-4 mb-2 flex items-start gap-2 text-xs text-danger">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" /> {errorMessage(update.error)}
        </div>
      )}

      {open && (
        <div className="space-y-4 border-t bg-background/30 px-4 py-4 pl-11">
          <div className="flex flex-wrap items-center gap-2">
            {nistId && <span className="font-mono text-[11px] text-muted-foreground">NIST {nistId}</span>}
            {poamProhibited && <StatusPill status="not_met" label="POA&M prohibited" />}
            {partialDeduction != null && (
              <span className="font-mono text-[11px] text-muted-foreground">partial = −{partialDeduction} pt</span>
            )}
            {req.assessed_at && (
              <span className="font-mono text-[11px] text-muted-foreground">assessed {req.assessed_at.slice(0, 10)}</span>
            )}
          </div>

          {req.description && (
            <div>
              <Eyebrow className="mb-1">requirement</Eyebrow>
              <p className="max-w-4xl whitespace-pre-line text-sm text-muted-foreground">{req.description}</p>
            </div>
          )}

          <div className="grid gap-3 lg:grid-cols-2">
            <div className="lg:col-span-2">
              <Label htmlFor={`impl-${req.requirement_id}`}>Implementation statement</Label>
              <Textarea
                id={`impl-${req.requirement_id}`}
                value={statement}
                onChange={(e) => setStatement(e.target.value)}
                disabled={!canWrite}
                placeholder="How is this requirement implemented? This text is printed in the SSP."
                className="min-h-[96px]"
              />
            </div>
            <div>
              <Label htmlFor={`role-${req.requirement_id}`}>Responsible role</Label>
              <Input
                id={`role-${req.requirement_id}`}
                value={role}
                onChange={(e) => setRole(e.target.value)}
                disabled={!canWrite}
                placeholder="e.g. IT Security Manager"
              />
            </div>
            <div>
              <Label htmlFor={`notes-${req.requirement_id}`}>Notes</Label>
              <Textarea
                id={`notes-${req.requirement_id}`}
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                disabled={!canWrite}
                className="min-h-[36px]"
                rows={2}
              />
            </div>
          </div>

          {canWrite && (
            <div className="flex items-center gap-3">
              <Button size="sm" onClick={saveDetails} disabled={!dirty || update.isPending}>
                {update.isPending ? <Loader2 className="animate-spin" /> : <Check />} Save details
              </Button>
              {saved && !dirty && <span className="font-mono text-xs text-success">saved</span>}
            </div>
          )}

          <div className="grid gap-4 lg:grid-cols-2">
            <div>
              <Eyebrow className="mb-2">confirmed evidence ({req.confirmed_documents.length})</Eyebrow>
              {req.confirmed_documents.length === 0 ? (
                <div className="rounded-lg border border-dashed p-3 text-xs text-muted-foreground">
                  No confirmed documents. This requirement has no accepted evidence.
                </div>
              ) : (
                <ul className="space-y-2">
                  {req.confirmed_documents.map((d) => (
                    <DocLink key={d.mapping_id} doc={d} />
                  ))}
                </ul>
              )}
            </div>
            <div>
              <div className="mb-2 flex items-center justify-between gap-2">
                <Eyebrow>suggested documents ({req.suggested_documents.length})</Eyebrow>
                {req.suggested_documents.length > 0 && (
                  <Link href="/mappings" className="inline-flex items-center gap-1 text-xs text-primary hover:underline">
                    <Link2 className="h-3 w-3" /> Mapping queue
                  </Link>
                )}
              </div>
              {req.suggested_documents.length === 0 ? (
                <div className="rounded-lg border border-dashed p-3 text-xs text-muted-foreground">No pending suggestions.</div>
              ) : (
                <ul className="space-y-2">
                  {req.suggested_documents.map((d) => (
                    <DocLink key={d.mapping_id} doc={d} suggested />
                  ))}
                </ul>
              )}
            </div>
          </div>

          {req.controls.length > 0 && (
            <div>
              <Eyebrow className="mb-2">linked controls</Eyebrow>
              <div className="flex flex-wrap gap-2">
                {req.controls.map((c) => (
                  <Link
                    key={c.id}
                    href={`/controls/${c.id}`}
                    className="inline-flex items-center gap-2 rounded-md border bg-background/40 px-2 py-1 text-xs hover:border-primary/40"
                  >
                    <ShieldCheck className="h-3 w-3 text-muted-foreground" />
                    <span className="max-w-[280px] truncate">{c.title}</span>
                    <span className="font-mono text-[10px] text-muted-foreground">{c.status}</span>
                  </Link>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ domain section

function DomainSection({
  domain,
  rows,
  score,
  open,
  onToggle,
  orgId,
  frameworkId,
  canWrite,
}: {
  domain: AssessmentDomain;
  rows: AssessmentRequirement[];
  score: DomainScore | undefined;
  open: boolean;
  onToggle: () => void;
  orgId: string;
  frameworkId: string;
  canWrite: boolean;
}) {
  const counts = useMemo(() => {
    const c: Record<AssessmentStatus, number> = { met: 0, partially_met: 0, not_met: 0, not_applicable: 0, not_assessed: 0 };
    for (const r of domain.requirements) c[r.effective_status] += 1;
    return c;
  }, [domain.requirements]);

  return (
    <section className="overflow-hidden rounded-xl border bg-card/70">
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        className="flex w-full flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3 text-left hover:bg-muted/20"
      >
        {open ? <ChevronDown className="h-4 w-4 text-muted-foreground" /> : <ChevronRight className="h-4 w-4 text-muted-foreground" />}
        <span className="font-mono text-sm font-semibold text-primary">{domain.code}</span>
        <span className="min-w-[160px] flex-1 truncate text-sm font-medium">{domain.name}</span>
        <span className="hidden w-40 sm:block">
          <StatusCountsBar counts={counts} />
        </span>
        <span className="flex gap-2 font-mono text-[11px] tabular-nums">
          <span className="text-success">{counts.met}</span>
          <span className="text-warning">{counts.partially_met}</span>
          <span className="text-danger">{counts.not_met}</span>
          <span className="text-info">{counts.not_applicable}</span>
          <span className="text-muted-foreground">{counts.not_assessed}</span>
        </span>
        <span className="w-24 shrink-0 text-right font-mono text-[11px] text-muted-foreground">
          {rows.length !== domain.requirements.length ? `${rows.length}/` : ""}
          {domain.requirements.length} req
          {score ? ` · ${Math.round(score.score_pct)}%` : ""}
        </span>
      </button>
      {open && (
        <div className="border-t">
          {rows.length === 0 ? (
            <div className="px-4 py-6 text-center text-xs text-muted-foreground">No requirements match the current filters.</div>
          ) : (
            rows.map((r) => <RequirementRow key={r.requirement_id} req={r} orgId={orgId} frameworkId={frameworkId} canWrite={canWrite} />)
          )}
        </div>
      )}
    </section>
  );
}

// ------------------------------------------------------------------ page

export default function AssessmentWorkspacePage() {
  const params = useParams<{ frameworkId: string }>();
  const frameworkId = params?.frameworkId ?? "";
  const orgId = useOrgId();
  const canWrite = useCanWrite();

  const [includeSuggestions, setIncludeSuggestions] = useState(false);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | AssessmentStatus>("all");
  const [domainFilter, setDomainFilter] = useState("all");
  const [onlyGaps, setOnlyGaps] = useState(false);
  const [onlyEvidence, setOnlyEvidence] = useState(false);
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());

  const assessment = useAssessment(orgId, frameworkId, includeSuggestions);
  const accept = useAcceptSuggestions(orgId, frameworkId);
  const [acceptMessage, setAcceptMessage] = useState<string | null>(null);

  const data = assessment.data;
  const domains = useMemo(() => data?.domains ?? [], [data]);

  const suggestionCount = useMemo(
    () => domains.reduce((n, d) => n + d.requirements.filter((r) => r.status === "not_assessed" && r.suggested_status).length, 0),
    [domains]
  );

  const filtersActive = !!search.trim() || statusFilter !== "all" || domainFilter !== "all" || onlyGaps || onlyEvidence;

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return domains
      .filter((d) => domainFilter === "all" || d.code === domainFilter)
      .map((d) => ({
        domain: d,
        rows: d.requirements.filter((r) => {
          if (q && !r.code.toLowerCase().includes(q) && !r.title.toLowerCase().includes(q)) return false;
          if (statusFilter !== "all" && r.effective_status !== statusFilter) return false;
          if (onlyGaps && !GAP_STATUSES.includes(r.effective_status)) return false;
          if (onlyEvidence && r.evidence_count === 0 && r.confirmed_documents.length === 0) return false;
          return true;
        }),
      }))
      .filter((x) => !filtersActive || x.rows.length > 0);
  }, [domains, search, statusFilter, domainFilter, onlyGaps, onlyEvidence, filtersActive]);

  const shownCount = filtered.reduce((n, x) => n + x.rows.length, 0);
  const totalCount = domains.reduce((n, d) => n + d.requirements.length, 0);

  const toggleDomain = (code: string) =>
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(code)) next.delete(code);
      else next.add(code);
      return next;
    });

  const doAccept = async () => {
    setAcceptMessage(null);
    try {
      const r = await accept.mutateAsync();
      setAcceptMessage(r.message);
    } catch {
      /* surfaced through accept.error */
    }
  };

  const fw = data?.framework;
  const score = data?.score;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="assessment workspace"
        title={fw ? `${fw.name} · v${fw.version}` : "Assessment"}
        description={fw?.category ?? undefined}
        actions={
          <>
            <Button asChild variant="ghost" size="sm">
              <Link href="/assessments">
                <ArrowLeft /> All frameworks
              </Link>
            </Button>
            <Button asChild variant="outline" size="sm">
              <Link href={`/deliverables?framework=${frameworkId}`}>
                <FileText /> SSP · POA&amp;M · Score report
              </Link>
            </Button>
            <Button
              size="sm"
              onClick={doAccept}
              disabled={!canWrite || suggestionCount === 0 || accept.isPending}
              title={canWrite ? "Accept evidence-based suggestions as reviewer assessments" : "Your role cannot accept suggestions"}
            >
              {accept.isPending ? <Loader2 className="animate-spin" /> : <Sparkles />}
              Accept {suggestionCount} suggestion{suggestionCount === 1 ? "" : "s"}
            </Button>
          </>
        }
      />

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card/70 px-4 py-3">
        <Toggle
          checked={includeSuggestions}
          onChange={setIncludeSuggestions}
          label="Include evidence-based suggestions in score"
        />
        <span className="text-xs text-muted-foreground">
          {includeSuggestions
            ? "Score shown is provisional: suggested statuses count until a reviewer accepts or overrides them."
            : "Score reflects reviewer decisions only. Unassessed requirements count as not met."}
        </span>
      </div>

      {accept.error && (
        <Callout tone="danger" title="Could not accept suggestions">
          {errorMessage(accept.error)}
        </Callout>
      )}
      {acceptMessage && !accept.error && (
        <Callout tone="success" title="Suggestions accepted">
          {acceptMessage}
        </Callout>
      )}

      {assessment.isLoading || !orgId ? (
        <div className="space-y-4">
          <Skeleton className="h-64 w-full rounded-xl" />
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-24 rounded-xl" />
            ))}
          </div>
          <Skeleton className="h-96 w-full rounded-xl" />
        </div>
      ) : assessment.error ? (
        <Callout tone="danger" title="Could not load this assessment">
          {errorMessage(assessment.error)} — the framework may not have been selected for this organization.{" "}
          <Link href="/assessments" className="text-primary hover:underline">
            Back to frameworks
          </Link>
        </Callout>
      ) : !data || !score ? null : (
        <>
          <ScorePanel score={score} />

          {score.caveats.length > 0 && (
            <div className="space-y-2">
              {score.caveats.map((c, i) => (
                <Callout key={i} tone="warning">
                  {c}
                </Callout>
              ))}
            </div>
          )}

          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            <StatCard label="Met" value={score.counts.met ?? 0} tone="success" hint="requirements" />
            <StatCard label="Partially met" value={score.counts.partially_met ?? 0} tone="warning" hint="requirements" />
            <StatCard label="Not met" value={score.counts.not_met ?? 0} tone="danger" hint="requirements" />
            <StatCard label="Not applicable" value={score.counts.not_applicable ?? 0} tone="info" hint="excluded from score" />
            <StatCard label="Not assessed" value={score.counts.not_assessed ?? 0} hint="scored as not met" />
          </div>
          <StatusCountsBar counts={score.counts} />

          {/* ---------------------------------------------------------- workspace */}
          <div className="space-y-4">
            <div className="flex items-end justify-between gap-3">
              <div>
                <Eyebrow>requirements workspace</Eyebrow>
                <h2 className="text-lg font-semibold">Assess requirements</h2>
              </div>
              <div className="flex items-center gap-2 font-mono text-xs text-muted-foreground">
                <span>
                  {shownCount}/{totalCount} shown
                </span>
                <Button variant="ghost" size="sm" onClick={() => setCollapsed(new Set())}>
                  Expand all
                </Button>
                <Button variant="ghost" size="sm" onClick={() => setCollapsed(new Set(domains.map((d) => d.code)))}>
                  Collapse all
                </Button>
              </div>
            </div>

            {!canWrite && <Callout tone="info">Read-only: your role cannot change assessments.</Callout>}

            <div className="grid gap-3 rounded-xl border bg-card/70 p-3 md:grid-cols-[minmax(200px,1fr)_180px_220px_auto]">
              <div className="relative">
                <Search className="pointer-events-none absolute left-2.5 top-2.5 h-4 w-4 text-muted-foreground" />
                <Input
                  aria-label="Search requirements by code or title"
                  placeholder="Search code or title…"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  className="pl-8"
                />
              </div>
              <Select
                aria-label="Filter by status"
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value as "all" | AssessmentStatus)}
              >
                <option value="all">All statuses</option>
                {STATUS_ORDER.map((s) => (
                  <option key={s} value={s}>
                    {STATUS_LABEL[s]}
                  </option>
                ))}
              </Select>
              <Select aria-label="Filter by domain" value={domainFilter} onChange={(e) => setDomainFilter(e.target.value)}>
                <option value="all">All domains</option>
                {domains.map((d) => (
                  <option key={d.code} value={d.code}>
                    {d.code} — {d.name}
                  </option>
                ))}
              </Select>
              <div className="flex flex-wrap items-center gap-4">
                <Toggle checked={onlyGaps} onChange={setOnlyGaps} label="Only gaps" />
                <Toggle checked={onlyEvidence} onChange={setOnlyEvidence} label="Only with evidence" />
              </div>
            </div>

            {filtered.length === 0 ? (
              <EmptyState
                icon={Search}
                title={totalCount === 0 ? "No requirements in this framework" : "No requirements match the filters"}
                description={totalCount === 0 ? undefined : "Adjust or clear the filters to see more requirements."}
                action={
                  filtersActive ? (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={() => {
                        setSearch("");
                        setStatusFilter("all");
                        setDomainFilter("all");
                        setOnlyGaps(false);
                        setOnlyEvidence(false);
                      }}
                    >
                      Clear filters
                    </Button>
                  ) : undefined
                }
              />
            ) : (
              <div className="space-y-3">
                {filtered.map(({ domain, rows }) => (
                  <DomainSection
                    key={domain.code}
                    domain={domain}
                    rows={rows}
                    score={score.domain_scores.find((s) => s.code === domain.code)}
                    open={!collapsed.has(domain.code)}
                    onToggle={() => toggleDomain(domain.code)}
                    orgId={orgId}
                    frameworkId={frameworkId}
                    canWrite={canWrite}
                  />
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
