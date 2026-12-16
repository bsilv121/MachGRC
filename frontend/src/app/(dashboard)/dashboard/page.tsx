"use client";

import Link from "next/link";
import {
  ArrowRight,
  CheckCircle2,
  Circle,
  FileCheck,
  FileOutput,
  FolderInput,
  Gauge,
  Link2,
  ListChecks,
  Shield,
  AlertTriangle,
  FileText,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { PageHeader, EmptyState } from "@/components/console/page-header";
import { StatCard } from "@/components/console/stat-card";
import { StatusPill } from "@/components/console/status-pill";
import { ScoreRing } from "@/components/console/score-ring";
import { useComplianceOverview, useDocuments } from "@/hooks/use-machgrc";
import { useControlStats, usePolicyStats, useRiskStats } from "@/hooks/use-api";
import { useOrgId } from "@/hooks/use-org-id";
import { useAuth } from "@/providers/auth-provider";
import type { OverviewFramework } from "@/lib/machgrc-types";

function headline(fw: OverviewFramework): { value: string; sub: string; ring: number } {
  if (fw.method === "sprs" && fw.sprs !== null) {
    // map SPRS (-203..110) onto a 0..100 ring
    return { value: String(fw.sprs), sub: "SPRS", ring: Math.max(0, ((fw.sprs + 203) / 313) * 100) };
  }
  if (fw.method === "pass_fail") {
    return { value: fw.level1_met ? "MET" : "NOT MET", sub: "Level 1", ring: fw.level1_met ? 100 : fw.score_pct };
  }
  return { value: `${Math.round(fw.score_pct)}%`, sub: fw.rating, ring: fw.score_pct };
}

function Segments({ fw }: { fw: OverviewFramework }) {
  const c = fw.counts;
  const total = fw.total_requirements || 1;
  const parts: [string, number, string][] = [
    ["Met", c.met, "bg-success"],
    ["Partially met", c.partially_met, "bg-warning"],
    ["Not met", c.not_met, "bg-danger"],
    ["N/A", c.not_applicable, "bg-info"],
    ["Not assessed", c.not_assessed, "bg-muted-foreground/30"],
  ];
  return (
    <div className="flex h-1.5 w-full overflow-hidden rounded-full bg-muted">
      {parts.map(([label, n, color]) =>
        n > 0 ? <div key={label} title={`${label}: ${n}`} className={color} style={{ width: `${(n / total) * 100}%` }} /> : null
      )}
    </div>
  );
}

function FrameworkCard({ fw }: { fw: OverviewFramework }) {
  const h = headline(fw);
  return (
    <Link
      href={`/assessments/${fw.id}`}
      className="group flex gap-4 rounded-xl border bg-card/70 p-4 transition-colors hover:border-primary/50 hover:bg-card"
    >
      <ScoreRing value={h.ring} label={h.value} sublabel={h.sub} size={104} stroke={8} />
      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="truncate text-sm font-semibold">{fw.name}</div>
            <div className="truncate font-mono text-[11px] text-muted-foreground">{fw.version}</div>
          </div>
          <ArrowRight className="h-4 w-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5 group-hover:text-primary" />
        </div>
        <div className="mt-3 space-y-2">
          <Segments fw={fw} />
          <div className="flex flex-wrap gap-x-3 gap-y-1 font-mono text-[10px] text-muted-foreground">
            <span>{fw.assessed_pct}% assessed</span>
            <span>{fw.requirements_with_evidence}/{fw.total_requirements} with evidence</span>
          </div>
          {fw.level2_status && <p className="line-clamp-2 text-[11px] leading-snug text-muted-foreground">{fw.level2_status}</p>}
        </div>
      </div>
    </Link>
  );
}

export default function DashboardPage() {
  const orgId = useOrgId();
  const { userInfo } = useAuth();
  const { data: overview, isLoading, error } = useComplianceOverview(orgId);
  const { data: recent } = useDocuments(orgId, { page_size: 6 });
  const { data: controlStats } = useControlStats(orgId);
  const { data: policyStats } = usePolicyStats(orgId);
  const { data: riskStats } = useRiskStats(orgId);

  const docs = overview?.documents;
  const frameworks = overview?.frameworks ?? [];
  const hasFramework = frameworks.length > 0;
  const hasDocs = (docs?.total ?? 0) > 0;
  const hasConfirmed = (docs?.mappings.confirmed ?? 0) > 0;
  const hasAssessed = frameworks.some((f) => f.assessed_pct > 0);

  const steps = [
    { done: hasFramework, title: "Select frameworks", body: "HIPAA, PCI DSS, ISO 27001, SOC 2, CMMC L1 / L2", href: "/assessments", icon: Shield },
    { done: hasDocs, title: "Import policies & evidence", body: "PDF, DOCX, PNG or JPEG — imported on the Policies and Evidence pages", href: "/policies?tab=documents", icon: FolderInput },
    { done: hasConfirmed, title: "Review mappings", body: `${docs?.mappings.suggested ?? 0} suggestion(s) awaiting review`, href: "/mappings", icon: Link2 },
    { done: hasAssessed, title: "Assess requirements", body: "Mark each requirement met, partially met or not met", href: "/assessments", icon: Gauge },
    { done: false, title: "Generate results", body: "SSP, POA&M and score report — export to DOCX, PDF and XLSX", href: "/results", icon: FileOutput },
  ];
  const nextIndex = steps.findIndex((s) => !s.done);

  return (
    <>
      <PageHeader
        eyebrow="mission control"
        title={`Welcome back${userInfo?.name ? `, ${userInfo.name.split(" ")[0]}` : ""}`}
        description="Your compliance posture across the frameworks you evaluate against — driven by the documents and evidence you import."
        actions={
          <>
            <Button variant="outline" asChild>
              <Link href="/assessments">Frameworks</Link>
            </Button>
            <Button asChild>
              <Link href="/policies?tab=documents">
                <FolderInput /> Import documents
              </Link>
            </Button>
          </>
        }
      />

      {error && (
        <div className="rounded-xl border border-danger/40 bg-danger/10 p-4 text-sm text-danger">
          Couldn&apos;t load your posture: {(error as Error).message}
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Frameworks selected" value={isLoading ? "–" : frameworks.length} hint={`${overview?.available_frameworks ?? 0} available`} icon={Shield} tone="primary" />
        <StatCard label="Documents" value={isLoading ? "–" : docs?.total ?? 0} hint={`${(docs?.by_status.processing ?? 0) + (docs?.by_status.uploaded ?? 0)} analyzing`} icon={FolderInput} tone="info" />
        <StatCard label="Awaiting review" value={isLoading ? "–" : docs?.mappings.suggested ?? 0} hint="suggested mappings" icon={Link2} tone={(docs?.mappings.suggested ?? 0) > 0 ? "warning" : "neutral"} />
        <StatCard label="Evidence confirmed" value={isLoading ? "–" : docs?.mappings.confirmed ?? 0} hint="mappings confirmed" icon={FileCheck} tone="success" />
      </div>

      <div className="grid gap-6 xl:grid-cols-3">
        <div className="space-y-6 xl:col-span-2">
          <section>
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-mono text-xs uppercase tracking-[0.16em] text-muted-foreground">Framework posture</h2>
              <Link href="/assessments" className="text-xs text-primary hover:underline">
                Manage frameworks
              </Link>
            </div>
            {isLoading ? (
              <div className="grid gap-3 md:grid-cols-2">
                <Skeleton className="h-36 rounded-xl" />
                <Skeleton className="h-36 rounded-xl" />
              </div>
            ) : hasFramework ? (
              <div className="grid gap-3 md:grid-cols-2">
                {frameworks.map((fw) => (
                  <FrameworkCard key={fw.id} fw={fw} />
                ))}
              </div>
            ) : (
              <EmptyState
                icon={Shield}
                title="No frameworks selected yet"
                description="Pick the frameworks you want to evaluate against. Each requirement becomes a control you can attach evidence to."
                action={
                  <Button asChild>
                    <Link href="/assessments">Select frameworks</Link>
                  </Button>
                }
              />
            )}
          </section>

          <section>
            <div className="mb-3 flex items-center justify-between">
              <h2 className="font-mono text-xs uppercase tracking-[0.16em] text-muted-foreground">Document activity</h2>
              <Link href="/policies?tab=documents" className="text-xs text-primary hover:underline">
                View all
              </Link>
            </div>
            <div className="overflow-hidden rounded-xl border bg-card/70">
              {recent?.items.length ? (
                <ul className="divide-y">
                  {recent.items.map((d) => (
                    <li key={d.id}>
                      <Link href={`/documents/${d.id}`} className="flex items-center gap-3 px-4 py-3 hover:bg-accent/40">
                        <FileText className="h-4 w-4 shrink-0 text-muted-foreground" />
                        <div className="min-w-0 flex-1">
                          <div className="truncate text-sm font-medium">{d.title}</div>
                          <div className="truncate font-mono text-[11px] text-muted-foreground">
                            {d.filename} · {d.mapping_counts.suggested} suggested · {d.mapping_counts.confirmed} confirmed
                          </div>
                        </div>
                        <StatusPill status={d.doc_type} />
                        <StatusPill status={d.status} />
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : (
                <div className="px-4 py-10 text-center text-sm text-muted-foreground">
                  No documents imported yet.{" "}
                  <Link href="/policies?tab=documents" className="text-primary hover:underline">
                    Import your first policy or evidence file
                  </Link>
                  .
                </div>
              )}
            </div>
          </section>
        </div>

        <div className="space-y-6">
          <section>
            <h2 className="mb-3 font-mono text-xs uppercase tracking-[0.16em] text-muted-foreground">Workflow</h2>
            <ol className="space-y-2">
              {steps.map((s, i) => (
                <li key={s.title}>
                  <Link
                    href={s.href}
                    className={cn(
                      "flex items-start gap-3 rounded-xl border p-3 transition-colors hover:border-primary/50",
                      i === nextIndex ? "border-primary/40 bg-primary/5 glow-primary" : "bg-card/50"
                    )}
                  >
                    {s.done ? (
                      <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-success" />
                    ) : (
                      <Circle className={cn("mt-0.5 h-4 w-4 shrink-0", i === nextIndex ? "text-primary" : "text-muted-foreground/50")} />
                    )}
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5 text-sm font-medium">
                        <span className="font-mono text-[10px] text-muted-foreground">0{i + 1}</span>
                        {s.title}
                      </div>
                      <div className="text-xs text-muted-foreground">{s.body}</div>
                    </div>
                  </Link>
                </li>
              ))}
            </ol>
          </section>

          <section>
            <h2 className="mb-3 font-mono text-xs uppercase tracking-[0.16em] text-muted-foreground">Programme</h2>
            <div className="grid grid-cols-2 gap-3">
              <StatCard label="Controls" value={controlStats?.total ?? "–"} hint={`${controlStats?.implemented ?? 0} implemented`} icon={ListChecks} />
              <StatCard label="Policies" value={policyStats?.total ?? "–"} hint={`${policyStats?.published ?? 0} published`} icon={FileText} />
              <StatCard label="Risks" value={riskStats?.total ?? "–"} hint="in register" icon={AlertTriangle} tone="warning" />
              <StatCard label="Frameworks" value={overview?.available_frameworks ?? "–"} hint="preloaded" icon={Shield} tone="primary" />
            </div>
          </section>
        </div>
      </div>
    </>
  );
}
