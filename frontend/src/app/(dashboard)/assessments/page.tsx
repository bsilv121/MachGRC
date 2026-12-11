"use client";

import { useState } from "react";
import Link from "next/link";
import { AlertTriangle, ArrowRight, CheckCircle2, ClipboardCheck, Loader2, Plus, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState, PageHeader } from "@/components/console/page-header";
import { ScoreRing } from "@/components/console/score-ring";
import { Callout, Eyebrow, StatusCountsBar, errorMessage, formatSprs, sprsToPct, useCanWrite } from "@/components/assessments/shared";
import { useComplianceOverview, useFrameworkCatalog, useSetFrameworkSelection } from "@/hooks/use-machgrc";
import { useOrgId } from "@/hooks/use-org-id";
import { cn } from "@/lib/utils";
import type { FrameworkCatalogItem, OverviewFramework } from "@/lib/machgrc-types";

function headline(o: OverviewFramework): { ring: number; label: string; sub: string; text: string; tone: "success" | "warning" | "danger" | "primary" } {
  if (o.method === "sprs" && o.sprs != null) {
    const ring = sprsToPct(o.sprs);
    return {
      ring,
      label: formatSprs(o.sprs),
      sub: "SPRS",
      text: o.level2_status ?? "SPRS score (−203…110)",
      tone: o.sprs >= 88 ? "success" : o.sprs >= 0 ? "warning" : "danger",
    };
  }
  if (o.method === "pass_fail") {
    const met = o.level1_met === true;
    const total = o.total_requirements || 1;
    return {
      ring: met ? 100 : ((o.counts.met ?? 0) / total) * 100,
      label: met ? "Met" : "Not met",
      sub: "Level 1",
      text: met ? "All practices met" : "All practices must be met — no POA&M allowed",
      tone: met ? "success" : "danger",
    };
  }
  return {
    ring: o.score_pct,
    label: `${Math.round(o.score_pct)}%`,
    sub: "score",
    text: o.rating,
    tone: o.score_pct >= 90 ? "success" : o.score_pct >= 70 ? "primary" : o.score_pct >= 50 ? "warning" : "danger",
  };
}

function FrameworkCard({
  fw,
  overview,
  overviewLoading,
  canWrite,
}: {
  fw: FrameworkCatalogItem;
  overview: OverviewFramework | undefined;
  overviewLoading: boolean;
  canWrite: boolean;
}) {
  const orgId = useOrgId();
  const select = useSetFrameworkSelection(orgId);
  const [confirming, setConfirming] = useState(false);
  const [result, setResult] = useState<string | null>(null);

  const apply = async () => {
    setConfirming(false);
    setResult(null);
    try {
      const r = await select.mutateAsync({ frameworkId: fw.id, selected: !fw.selected });
      setResult(
        r.selected
          ? `Selected — ${r.controls_created} control${r.controls_created === 1 ? "" : "s"} created`
          : "Framework deselected"
      );
    } catch {
      /* surfaced through select.error */
    }
  };

  const h = fw.selected && overview ? headline(overview) : null;

  return (
    <div
      className={cn(
        "flex flex-col rounded-xl border bg-card/70 p-5 transition-colors",
        fw.selected ? "border-primary/30" : "opacity-70 hover:opacity-100"
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <Eyebrow>{fw.category ?? "framework"}</Eyebrow>
          <h2 className="mt-1 text-base font-semibold leading-tight">{fw.name}</h2>
          <div className="mt-0.5 font-mono text-xs text-muted-foreground">{/^\d/.test(fw.version) ? "v" : ""}{fw.version}</div>
        </div>
        <div className="shrink-0 text-right">
          <div className="font-mono text-xl font-semibold tabular-nums">{fw.requirement_count}</div>
          <Eyebrow>requirements</Eyebrow>
        </div>
      </div>

      {fw.description && <p className="mt-3 line-clamp-3 text-sm text-muted-foreground">{fw.description}</p>}

      {fw.selected && (
        <div className="mt-4 rounded-lg border bg-background/40 p-4">
          {overviewLoading && !overview ? (
            <Skeleton className="h-28 w-full" />
          ) : overview && h ? (
            <>
              <div className="flex items-center gap-4">
                <ScoreRing value={h.ring} label={h.label} sublabel={h.sub} size={104} stroke={8} tone={h.tone} />
                <div className="min-w-0 flex-1 space-y-2">
                  <div className="text-sm font-medium leading-snug">{h.text}</div>
                  <div className="grid grid-cols-2 gap-2">
                    <div>
                      <div className="font-mono text-sm tabular-nums">{Math.round(overview.assessed_pct)}%</div>
                      <Eyebrow>assessed</Eyebrow>
                    </div>
                    <div>
                      <div className="font-mono text-sm tabular-nums">
                        {overview.requirements_with_evidence}/{overview.total_requirements}
                      </div>
                      <Eyebrow>with evidence</Eyebrow>
                    </div>
                  </div>
                </div>
              </div>
              <StatusCountsBar counts={overview.counts} legend className="mt-4" />
            </>
          ) : (
            <div className="font-mono text-xs text-muted-foreground">
              {fw.assessed_count}/{fw.requirement_count} assessed · {fw.requirements_with_evidence} with evidence
            </div>
          )}
        </div>
      )}

      {select.error && (
        <div role="alert" className="mt-3 flex items-start gap-2 text-xs text-danger">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
          {errorMessage(select.error)}
        </div>
      )}
      {result && !select.error && (
        <div className="mt-3 flex items-center gap-2 font-mono text-xs text-success">
          <CheckCircle2 className="h-3.5 w-3.5" />
          {result}
        </div>
      )}

      {confirming && (
        <div className="mt-3 rounded-lg border border-warning/30 bg-warning/10 p-3 text-xs">
          <p className="text-muted-foreground">
            {fw.selected
              ? `Deselect ${fw.name}? It will no longer be assessed or scored for this organization.`
              : `Select ${fw.name}? This creates one control per requirement (${fw.requirement_count}) and starts evaluating the organization against it.`}
          </p>
          <div className="mt-2 flex gap-2">
            <Button size="sm" onClick={apply} variant={fw.selected ? "destructive" : "default"}>
              {fw.selected ? "Deselect" : "Select & provision controls"}
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setConfirming(false)}>
              <X /> Cancel
            </Button>
          </div>
        </div>
      )}

      <div className="mt-auto flex flex-wrap items-center gap-2 pt-4">
        {fw.selected ? (
          <>
            <Button asChild size="sm" className="flex-1">
              <Link href={`/assessments/${fw.id}`}>
                Open assessment <ArrowRight />
              </Link>
            </Button>
            <Button
              size="sm"
              variant="outline"
              disabled={!canWrite || select.isPending}
              onClick={() => setConfirming(true)}
              title={canWrite ? undefined : "Your role cannot change framework selection"}
            >
              {select.isPending && <Loader2 className="animate-spin" />} Deselect
            </Button>
          </>
        ) : (
          <Button
            size="sm"
            variant="outline"
            className="w-full border-primary/40 text-primary hover:bg-primary/10 hover:text-primary"
            disabled={!canWrite || select.isPending}
            onClick={() => setConfirming(true)}
            title={canWrite ? undefined : "Your role cannot change framework selection"}
          >
            {select.isPending ? <Loader2 className="animate-spin" /> : <Plus />} Select framework
          </Button>
        )}
      </div>
    </div>
  );
}

export default function AssessmentsPage() {
  const orgId = useOrgId();
  const canWrite = useCanWrite();
  const catalog = useFrameworkCatalog(orgId);
  const overview = useComplianceOverview(orgId);

  const frameworks = catalog.data ?? [];
  const selectedCount = frameworks.filter((f) => f.selected).length;

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="mission control"
        title="Assessments"
        description="Choose the frameworks this organization is evaluated against, then assess every requirement. Selecting a framework provisions one control per requirement."
        actions={
          <span className="font-mono text-xs text-muted-foreground">
            {selectedCount}/{frameworks.length} frameworks selected
          </span>
        }
      />

      <Callout tone="warning" title="Unassessed requirements are scored as not met">
        Nothing is assumed compliant. Evidence-based statuses are only suggestions until a reviewer accepts them, and every
        requirement without a reviewer decision counts against the score.
      </Callout>

      {!canWrite && (
        <Callout tone="info">Your role has read-only access: you can open assessments but not change framework selection.</Callout>
      )}

      {catalog.isLoading || !orgId ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-72 w-full rounded-xl" />
          ))}
        </div>
      ) : catalog.error ? (
        <Callout tone="danger" title="Could not load frameworks">
          {errorMessage(catalog.error)}
        </Callout>
      ) : frameworks.length === 0 ? (
        <EmptyState icon={ClipboardCheck} title="No frameworks available" description="The framework catalog is empty. Seed the compliance frameworks on the backend." />
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {frameworks.map((fw) => (
            <FrameworkCard
              key={fw.id}
              fw={fw}
              overview={overview.data?.frameworks.find((o) => o.id === fw.id)}
              overviewLoading={overview.isLoading}
              canWrite={canWrite}
            />
          ))}
        </div>
      )}

      {overview.error && (
        <Callout tone="warning" title="Posture overview unavailable">
          {errorMessage(overview.error)}
        </Callout>
      )}
    </div>
  );
}
