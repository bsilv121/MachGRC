"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  Check,
  CheckCheck,
  Download,
  Loader2,
  Pencil,
  Plus,
  RefreshCw,
  Trash2,
  X,
} from "lucide-react";
import { EmptyState } from "@/components/console/page-header";
import { StatusPill } from "@/components/console/status-pill";
import { Terminal } from "@/components/console/terminal";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label, Select, Textarea } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { MappingCard, type ReviewAction } from "@/components/documents/mapping-card";
import {
  DOC_TYPE_OPTIONS,
  canImport,
  canReview,
  errorMessage,
  formatBytes,
  formatDateTime,
  libraryHref,
  libraryLabel,
} from "@/components/documents/utils";
import { useOrgId } from "@/hooks/use-org-id";
import {
  downloadDocument,
  fetchDocumentBlobUrl,
  useAssessment,
  useBulkReviewMappings,
  useCreateManualMapping,
  useDeleteDocument,
  useDocument,
  useDocumentMappings,
  useDocumentText,
  useFrameworkCatalog,
  useReprocessDocument,
  useReviewMapping,
  useUpdateDocument,
} from "@/hooks/use-machgrc";
import { useAuth } from "@/providers/auth-provider";
import { cn } from "@/lib/utils";
import type { DocumentDetail, DocumentMapping, MappingStatus } from "@/lib/machgrc-types";

export default function DocumentFlowPage() {
  const params = useParams<{ id: string }>();
  const id = params?.id ?? "";
  const orgId = useOrgId();
  const { userInfo } = useAuth();
  const role = userInfo?.role;

  const [tab, setTab] = useState("mappings");
  const doc = useDocument(orgId, id);
  const mappings = useDocumentMappings(orgId, id);

  if (doc.isLoading || !orgId) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-72" />
        <Skeleton className="h-20 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }

  if (doc.isError || !doc.data) {
    return (
      <div className="space-y-4">
        <BackLink docType={doc.data?.doc_type} />
        <div role="alert" className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
          {errorMessage(doc.error, "Document not found")}
        </div>
      </div>
    );
  }

  const d = doc.data;
  const live = d.status === "processing" || d.status === "uploaded";

  return (
    <div className="space-y-5">
      <BackLink docType={d.doc_type} />
      <DocumentHeader doc={d} orgId={orgId} role={role} />
      <PipelineStrip doc={d} />

      {(d.status === "needs_ocr" || d.status === "failed") && (
        <div
          role="alert"
          className={cn(
            "flex items-start gap-3 rounded-xl border p-4 text-sm",
            d.status === "failed" ? "border-danger/30 bg-danger/10" : "border-warning/30 bg-warning/10"
          )}
        >
          <AlertTriangle className={cn("mt-0.5 h-4 w-4 shrink-0", d.status === "failed" ? "text-danger" : "text-warning")} />
          <div className="space-y-1">
            <div className="font-medium">
              {d.status === "failed" ? "Analysis failed" : "Text could not be extracted — OCR is required"}
            </div>
            <p className="font-mono text-xs text-muted-foreground">
              {d.extraction_error ?? "No error detail was recorded."}
            </p>
            <p className="text-xs text-muted-foreground">
              {d.status === "needs_ocr"
                ? "This file looks like a scan or image and no OCR engine is available on the server. Upload a text-based PDF/DOCX version, or ask an administrator to enable OCR and then re-analyze."
                : "Check the analysis log for details. You can re-analyze the document or upload a different copy."}
            </p>
          </div>
        </div>
      )}

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList className="h-auto flex-wrap">
          <TabsTrigger value="mappings">
            Mappings
            {mappings.data ? <span className="ml-1.5 font-mono text-[10px] opacity-70">{mappings.data.length}</span> : null}
          </TabsTrigger>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="text">Text</TabsTrigger>
          <TabsTrigger value="preview">Preview</TabsTrigger>
          <TabsTrigger value="log">Analysis log</TabsTrigger>
        </TabsList>

        <TabsContent value="mappings" className="mt-4">
          <MappingsTab doc={d} orgId={orgId} role={role} />
        </TabsContent>
        <TabsContent value="overview" className="mt-4">
          <OverviewTab doc={d} orgId={orgId} />
        </TabsContent>
        <TabsContent value="text" className="mt-4">
          <TextTab orgId={orgId} documentId={d.id} active={tab === "text"} />
        </TabsContent>
        <TabsContent value="preview" className="mt-4">
          <PreviewTab doc={d} orgId={orgId} />
        </TabsContent>
        <TabsContent value="log" className="mt-4">
          <Terminal
            title={`analysis.log — ${d.filename}`}
            live={live}
            maxHeight="28rem"
            lines={d.processing_log.map((l) => ({ ts: l.ts, level: l.level, message: l.message }))}
          />
        </TabsContent>
      </Tabs>
    </div>
  );
}

function BackLink({ docType }: { docType?: string | null }) {
  return (
    <Link
      href={libraryHref(docType)}
      className="inline-flex items-center gap-1.5 font-mono text-xs uppercase tracking-wider text-muted-foreground hover:text-primary"
    >
      <ArrowLeft className="h-3.5 w-3.5" /> {libraryLabel(docType)}
    </Link>
  );
}

// ------------------------------------------------------------------ header

function DocumentHeader({ doc, orgId, role }: { doc: DocumentDetail; orgId: string; role: string | undefined }) {
  const router = useRouter();
  const update = useUpdateDocument(orgId);
  const reprocess = useReprocessDocument(orgId);
  const remove = useDeleteDocument(orgId);
  const mayEdit = canReview(role);
  const mayImport = canImport(role);

  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(doc.title);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const active = doc.status === "processing" || doc.status === "uploaded";

  const saveTitle = async () => {
    const next = title.trim();
    if (!next || next === doc.title) {
      setEditing(false);
      setTitle(doc.title);
      return;
    }
    setError(null);
    try {
      await update.mutateAsync({ documentId: doc.id, data: { title: next } });
      setEditing(false);
    } catch (e) {
      setError(errorMessage(e, "Could not rename document"));
    }
  };

  const changeType = async (value: string) => {
    setError(null);
    try {
      await update.mutateAsync({ documentId: doc.id, data: { doc_type: value } });
    } catch (e) {
      setError(errorMessage(e, "Could not change document type"));
    }
  };

  const onDownload = async () => {
    setError(null);
    setDownloading(true);
    try {
      await downloadDocument(orgId, doc.id, doc.filename);
    } catch (e) {
      setError(errorMessage(e, "Download failed"));
    } finally {
      setDownloading(false);
    }
  };

  const onReprocess = async () => {
    setError(null);
    try {
      await reprocess.mutateAsync({ documentId: doc.id });
    } catch (e) {
      setError(errorMessage(e, "Could not re-analyze document"));
    }
  };

  const onDelete = async () => {
    setError(null);
    try {
      await remove.mutateAsync(doc.id);
      router.push(libraryHref(doc.doc_type));
    } catch (e) {
      setError(errorMessage(e, "Could not delete document"));
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1">
          <div className="mb-1 font-mono text-[11px] uppercase tracking-[0.18em] text-primary">document flow</div>
          {editing ? (
            <div className="flex max-w-xl items-center gap-2">
              <Input
                aria-label="Document title"
                value={title}
                autoFocus
                maxLength={500}
                onChange={(e) => setTitle(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") void saveTitle();
                  if (e.key === "Escape") {
                    setEditing(false);
                    setTitle(doc.title);
                  }
                }}
              />
              <Button size="icon" aria-label="Save title" disabled={update.isPending} onClick={saveTitle}>
                {update.isPending ? <Loader2 className="animate-spin" /> : <Check />}
              </Button>
              <Button
                size="icon"
                variant="ghost"
                aria-label="Cancel editing"
                onClick={() => {
                  setEditing(false);
                  setTitle(doc.title);
                }}
              >
                <X />
              </Button>
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <h1 className="truncate text-2xl font-semibold tracking-tight">{doc.title}</h1>
              {mayEdit && (
                <Button
                  size="icon"
                  variant="ghost"
                  aria-label="Edit title"
                  onClick={() => {
                    setTitle(doc.title);
                    setEditing(true);
                  }}
                >
                  <Pencil />
                </Button>
              )}
            </div>
          )}
          <div className="mt-1 flex flex-wrap items-center gap-2">
            <StatusPill status={doc.status} />
            {mayEdit ? (
              <Select
                aria-label="Document type"
                className="h-7 w-auto py-0 text-xs"
                value={doc.doc_type}
                disabled={update.isPending}
                onChange={(e) => void changeType(e.target.value)}
              >
                {DOC_TYPE_OPTIONS.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </Select>
            ) : (
              <StatusPill status={doc.doc_type} />
            )}
            <span className="font-mono text-[11px] text-muted-foreground">
              {doc.filename} · {formatBytes(doc.size_bytes)}
              {doc.doc_type_source === "user" ? " · type set manually" : " · type auto-detected"}
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" disabled={downloading} onClick={onDownload}>
            {downloading ? <Loader2 className="animate-spin" /> : <Download />} Download
          </Button>
          {mayImport && (
            <Button variant="outline" size="sm" disabled={active || reprocess.isPending} onClick={onReprocess}>
              <RefreshCw className={cn(reprocess.isPending && "animate-spin")} /> Re-analyze
            </Button>
          )}
          {mayEdit &&
            (confirmDelete ? (
              <div className="flex items-center gap-1.5 text-xs">
                <span className="text-danger">Delete document and its mappings?</span>
                <Button size="sm" variant="destructive" disabled={remove.isPending} onClick={onDelete}>
                  {remove.isPending ? <Loader2 className="animate-spin" /> : "Delete"}
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setConfirmDelete(false)}>
                  Cancel
                </Button>
              </div>
            ) : (
              <Button variant="outline" size="sm" className="hover:text-danger" onClick={() => setConfirmDelete(true)}>
                <Trash2 /> Delete
              </Button>
            ))}
        </div>
      </div>
      {error && (
        <div role="alert" className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
          {error}
        </div>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ pipeline

type StepState = "done" | "active" | "pending" | "failed" | "warning" | "attention";

interface Step {
  label: string;
  state: StepState;
  detail: string;
}

function derivePipeline(doc: DocumentDetail): Step[] {
  const { suggested, confirmed, rejected } = doc.mapping_counts;
  const total = suggested + confirmed + rejected;
  const extracted = doc.word_count != null;
  const classified = !!doc.summary || doc.keywords.length > 0;

  switch (doc.status) {
    case "uploaded":
      return [
        { label: "Ingest", state: "active", detail: "queued" },
        { label: "Extract", state: "pending", detail: "waiting" },
        { label: "Classify", state: "pending", detail: "waiting" },
        { label: "Map", state: "pending", detail: "waiting" },
        { label: "Review", state: "pending", detail: "waiting" },
      ];
    case "processing":
      return [
        { label: "Ingest", state: "done", detail: "stored" },
        {
          label: "Extract",
          state: extracted ? "done" : "active",
          detail: extracted ? `${doc.word_count} words` : "reading text…",
        },
        {
          label: "Classify",
          state: !extracted ? "pending" : classified ? "done" : "active",
          detail: !extracted ? "waiting" : classified ? doc.doc_type : "detecting type…",
        },
        {
          label: "Map",
          state: extracted && classified ? "active" : "pending",
          detail: extracted && classified ? "matching requirements…" : "waiting",
        },
        { label: "Review", state: "pending", detail: "waiting" },
      ];
    case "needs_ocr":
      return [
        { label: "Ingest", state: "done", detail: "stored" },
        { label: "Extract", state: "warning", detail: "needs OCR" },
        { label: "Classify", state: "pending", detail: "blocked" },
        { label: "Map", state: "pending", detail: "blocked" },
        { label: "Review", state: "pending", detail: "blocked" },
      ];
    case "failed":
      return [
        { label: "Ingest", state: "done", detail: "stored" },
        { label: "Extract", state: extracted ? "done" : "failed", detail: extracted ? `${doc.word_count} words` : "failed" },
        { label: "Classify", state: extracted ? (classified ? "done" : "failed") : "pending", detail: extracted && !classified ? "failed" : "—" },
        { label: "Map", state: extracted && classified ? "failed" : "pending", detail: extracted && classified ? "failed" : "—" },
        { label: "Review", state: "pending", detail: "—" },
      ];
    default:
      return [
        { label: "Ingest", state: "done", detail: "stored" },
        { label: "Extract", state: "done", detail: `${doc.word_count ?? 0} words` },
        { label: "Classify", state: "done", detail: doc.doc_type },
        { label: "Map", state: "done", detail: `${total} suggestion${total === 1 ? "" : "s"}` },
        total === 0
          ? { label: "Review", state: "pending", detail: "nothing to review" }
          : suggested > 0
            ? { label: "Review", state: "attention", detail: `${suggested} awaiting` }
            : { label: "Review", state: "done", detail: `${confirmed} confirmed · ${rejected} rejected` },
      ];
  }
}

const STEP_STYLE: Record<StepState, string> = {
  done: "border-success/30 bg-success/5 text-success",
  active: "border-info/40 bg-info/10 text-info",
  pending: "border-border bg-muted/20 text-muted-foreground",
  failed: "border-danger/40 bg-danger/10 text-danger",
  warning: "border-warning/40 bg-warning/10 text-warning",
  attention: "border-primary/40 bg-primary/10 text-primary",
};

function PipelineStrip({ doc }: { doc: DocumentDetail }) {
  const steps = derivePipeline(doc);
  return (
    <ol className="grid grid-cols-2 gap-2 sm:grid-cols-5" aria-label="Analysis pipeline">
      {steps.map((s, i) => (
        <li key={s.label} className={cn("relative rounded-xl border px-3 py-2.5", STEP_STYLE[s.state])}>
          <div className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-wider">
            <span className="opacity-60">{String(i + 1).padStart(2, "0")}</span>
            <span className="font-semibold">{s.label}</span>
            <span className="ml-auto">
              {s.state === "done" && <Check className="h-3.5 w-3.5" />}
              {s.state === "active" && <span className="live-dot block h-1.5 w-1.5 rounded-full bg-current" />}
              {s.state === "failed" && <X className="h-3.5 w-3.5" />}
              {s.state === "warning" && <AlertTriangle className="h-3.5 w-3.5" />}
              {s.state === "attention" && <span className="block h-1.5 w-1.5 rounded-full bg-current" />}
            </span>
          </div>
          <div className="mt-1 truncate text-xs text-foreground/80">{s.detail}</div>
        </li>
      ))}
    </ol>
  );
}

// ------------------------------------------------------------------ mappings

type MappingFilter = "all" | MappingStatus;

function MappingsTab({ doc, orgId, role }: { doc: DocumentDetail; orgId: string; role: string | undefined }) {
  const mappings = useDocumentMappings(orgId, doc.id);
  const review = useReviewMapping(orgId);
  const bulk = useBulkReviewMappings(orgId);
  const mayReview = canReview(role);

  const [filter, setFilter] = useState<MappingFilter>("all");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [confirmBulk, setConfirmBulk] = useState(false);
  const [manualOpen, setManualOpen] = useState(false);

  const items = useMemo(() => mappings.data ?? [], [mappings.data]);
  const counts = useMemo(
    () => ({
      all: items.length,
      suggested: items.filter((m) => m.status === "suggested").length,
      confirmed: items.filter((m) => m.status === "confirmed").length,
      rejected: items.filter((m) => m.status === "rejected").length,
    }),
    [items]
  );
  const eligible = useMemo(() => items.filter((m) => m.status === "suggested" && m.score >= 0.6).length, [items]);

  const grouped = useMemo(() => {
    const visible = items.filter((m) => filter === "all" || m.status === filter);
    const byFramework = new Map<string, DocumentMapping[]>();
    for (const m of visible) {
      const list = byFramework.get(m.framework_name) ?? [];
      list.push(m);
      byFramework.set(m.framework_name, list);
    }
    return Array.from(byFramework.entries())
      .map(([name, list]) => [name, [...list].sort((a, b) => b.score - a.score)] as const)
      .sort((a, b) => a[0].localeCompare(b[0]));
  }, [items, filter]);

  const onReview = async (mappingId: string, action: ReviewAction) => {
    setError(null);
    setNotice(null);
    try {
      await review.mutateAsync({ mappingId, action });
    } catch (e) {
      setError(errorMessage(e, `Could not ${action} mapping`));
    }
  };

  const onBulkConfirm = async () => {
    setError(null);
    setNotice(null);
    try {
      const res = await bulk.mutateAsync({ action: "confirm", documentId: doc.id, minScore: 0.6 });
      setNotice(res.message);
      setConfirmBulk(false);
    } catch (e) {
      setError(errorMessage(e, "Bulk confirm failed"));
    }
  };

  const filterButtons: { key: MappingFilter; label: string }[] = [
    { key: "all", label: "All" },
    { key: "suggested", label: "Suggested" },
    { key: "confirmed", label: "Confirmed" },
    { key: "rejected", label: "Rejected" },
  ];

  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-primary/20 bg-primary/5 px-3 py-2 text-xs text-muted-foreground">
        <span className="font-medium text-primary">Suggestions are not evidence.</span> A mapping only becomes an evidence
        record on its control after a reviewer confirms it.
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1" role="group" aria-label="Filter mappings by status">
          {filterButtons.map((f) => (
            <button
              key={f.key}
              type="button"
              aria-pressed={filter === f.key}
              onClick={() => setFilter(f.key)}
              className={cn(
                "rounded-full border px-2.5 py-1 font-mono text-[11px] transition-colors",
                filter === f.key
                  ? "border-primary/60 bg-primary/15 text-primary"
                  : "border-border text-muted-foreground hover:text-foreground"
              )}
            >
              {f.label} <span className="tabular-nums opacity-70">{counts[f.key]}</span>
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {mayReview &&
            (confirmBulk ? (
              <div className="flex items-center gap-1.5 text-xs">
                <span className="text-muted-foreground">
                  Confirm {eligible} suggestion{eligible === 1 ? "" : "s"} ≥ 60% as evidence?
                </span>
                <Button size="sm" disabled={bulk.isPending || eligible === 0} onClick={onBulkConfirm}>
                  {bulk.isPending ? <Loader2 className="animate-spin" /> : "Confirm"}
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setConfirmBulk(false)}>
                  Cancel
                </Button>
              </div>
            ) : (
              <Button size="sm" variant="outline" disabled={eligible === 0} onClick={() => setConfirmBulk(true)}>
                <CheckCheck /> Confirm all ≥ 60%
              </Button>
            ))}
          {mayReview && (
            <Button size="sm" variant={manualOpen ? "secondary" : "outline"} onClick={() => setManualOpen((o) => !o)}>
              <Plus /> Add mapping manually
            </Button>
          )}
        </div>
      </div>

      {manualOpen && mayReview && (
        <ManualMappingPanel
          orgId={orgId}
          documentId={doc.id}
          onDone={(msg) => {
            setNotice(msg);
            setManualOpen(false);
          }}
          onCancel={() => setManualOpen(false)}
        />
      )}

      {error && (
        <div role="alert" className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
          {error}
        </div>
      )}
      {notice && (
        <div role="status" className="rounded-lg border border-success/30 bg-success/10 px-3 py-2 text-sm text-success">
          {notice}
        </div>
      )}

      {mappings.isLoading ? (
        <div className="space-y-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <Skeleton key={i} className="h-36 w-full" />
          ))}
        </div>
      ) : mappings.isError ? (
        <div role="alert" className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
          {errorMessage(mappings.error, "Could not load mappings")}
        </div>
      ) : grouped.length === 0 ? (
        <EmptyState
          icon={CheckCheck}
          title={items.length === 0 ? "No mappings suggested" : "No mappings in this view"}
          description={
            items.length === 0
              ? doc.status === "processed"
                ? "No requirement matched this document. Make sure frameworks are selected, or add a mapping manually."
                : "Mappings appear here once the analysis has finished."
              : "Try another status filter."
          }
        />
      ) : (
        grouped.map(([framework, list]) => (
          <section key={framework} className="space-y-2">
            <h3 className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.16em] text-muted-foreground">
              {framework}
              <span className="rounded bg-muted/60 px-1.5 py-0.5 tabular-nums">{list.length}</span>
            </h3>
            <div className="space-y-2">
              {list.map((m) => (
                <MappingCard
                  key={m.id}
                  mapping={m}
                  canReview={mayReview}
                  pending={review.isPending && review.variables?.mappingId === m.id}
                  onReview={onReview}
                />
              ))}
            </div>
          </section>
        ))
      )}
    </div>
  );
}

function ManualMappingPanel({
  orgId,
  documentId,
  onDone,
  onCancel,
}: {
  orgId: string;
  documentId: string;
  onDone: (message: string) => void;
  onCancel: () => void;
}) {
  const catalog = useFrameworkCatalog(orgId);
  const create = useCreateManualMapping(orgId);
  const [frameworkId, setFrameworkId] = useState("");
  const [requirementId, setRequirementId] = useState("");
  const [controlId, setControlId] = useState("");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);

  const assessment = useAssessment(orgId, frameworkId);
  const selected = useMemo(() => (catalog.data ?? []).filter((f) => f.selected), [catalog.data]);
  const requirement = useMemo(
    () =>
      assessment.data?.domains.flatMap((d) => d.requirements).find((r) => r.requirement_id === requirementId) ?? null,
    [assessment.data, requirementId]
  );

  const submit = async () => {
    setError(null);
    try {
      await create.mutateAsync({
        documentId,
        requirementId,
        controlId: controlId || undefined,
        note: note.trim() || undefined,
      });
      onDone(`Mapped to ${requirement?.code ?? "requirement"} manually.`);
    } catch (e) {
      setError(errorMessage(e, "Could not create mapping"));
    }
  };

  return (
    <Card className="border-primary/20 bg-card/70">
      <CardHeader className="pb-3">
        <CardTitle className="text-sm">Add mapping manually</CardTitle>
        <CardDescription>
          Link this document to a requirement the analyzer missed. Reviewer-created mappings are recorded as manual.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="grid gap-3 md:grid-cols-2">
          <div>
            <Label htmlFor="manual-framework">Framework</Label>
            <Select
              id="manual-framework"
              value={frameworkId}
              onChange={(e) => {
                setFrameworkId(e.target.value);
                setRequirementId("");
                setControlId("");
              }}
            >
              <option value="">{catalog.isLoading ? "Loading…" : "Select a framework"}</option>
              {selected.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name} {f.version}
                </option>
              ))}
            </Select>
            {catalog.isSuccess && selected.length === 0 && (
              <p className="mt-1 text-xs text-warning">
                No frameworks selected.{" "}
                <Link href="/assessments" className="underline">
                  Select frameworks first
                </Link>
                .
              </p>
            )}
          </div>
          <div>
            <Label htmlFor="manual-requirement">Requirement</Label>
            <Select
              id="manual-requirement"
              value={requirementId}
              disabled={!frameworkId || assessment.isLoading}
              onChange={(e) => {
                setRequirementId(e.target.value);
                setControlId("");
              }}
            >
              <option value="">
                {!frameworkId ? "Pick a framework first" : assessment.isLoading ? "Loading requirements…" : "Select a requirement"}
              </option>
              {assessment.data?.domains.map((dom) => (
                <optgroup key={dom.code} label={`${dom.code} — ${dom.name}`}>
                  {dom.requirements.map((r) => (
                    <option key={r.requirement_id} value={r.requirement_id}>
                      {r.code} — {r.title}
                    </option>
                  ))}
                </optgroup>
              ))}
            </Select>
            {assessment.isError && (
              <p className="mt-1 text-xs text-danger">{errorMessage(assessment.error, "Could not load requirements")}</p>
            )}
          </div>
        </div>

        {requirement && requirement.controls.length > 0 && (
          <div>
            <Label htmlFor="manual-control">Control (optional)</Label>
            <Select id="manual-control" value={controlId} onChange={(e) => setControlId(e.target.value)}>
              <option value="">Use the requirement&apos;s default control</option>
              {requirement.controls.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title}
                </option>
              ))}
            </Select>
          </div>
        )}

        <div>
          <Label htmlFor="manual-note">Note (optional)</Label>
          <Textarea
            id="manual-note"
            placeholder="Why does this document support the requirement?"
            value={note}
            maxLength={2000}
            onChange={(e) => setNote(e.target.value)}
          />
        </div>

        {error && (
          <div role="alert" className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
            {error}
          </div>
        )}

        <div className="flex justify-end gap-2">
          <Button variant="ghost" size="sm" onClick={onCancel}>
            Cancel
          </Button>
          <Button size="sm" disabled={!requirementId || create.isPending} onClick={submit}>
            {create.isPending ? <Loader2 className="animate-spin" /> : <Plus />} Add mapping
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

// ------------------------------------------------------------------ overview

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="min-w-0">
      <div className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">{label}</div>
      <div className="mt-0.5 truncate font-mono text-xs">{children}</div>
    </div>
  );
}

function OverviewTab({ doc, orgId }: { doc: DocumentDetail; orgId: string }) {
  const catalog = useFrameworkCatalog(orgId);
  const frameworkNames = useMemo(() => {
    const byId = new Map((catalog.data ?? []).map((f) => [f.id, `${f.name} ${f.version}`.trim()]));
    return doc.framework_ids.map((fid) => byId.get(fid) ?? fid);
  }, [catalog.data, doc.framework_ids]);

  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <Card className="bg-card/70 lg:col-span-2">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">Summary</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          {doc.summary ? (
            <p className="text-sm leading-relaxed text-foreground/90">{doc.summary}</p>
          ) : (
            <p className="text-sm text-muted-foreground">
              {doc.status === "processed" ? "No summary was generated." : "A summary appears once the document is analyzed."}
            </p>
          )}
          <div>
            <div className="mb-1.5 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">Keywords</div>
            {doc.keywords.length === 0 ? (
              <span className="text-xs text-muted-foreground">—</span>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {doc.keywords.map((k) => (
                  <span key={k} className="rounded-full border bg-muted/40 px-2 py-0.5 font-mono text-[11px]">
                    {k}
                  </span>
                ))}
              </div>
            )}
          </div>
          <div>
            <div className="mb-1.5 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
              Analysed against
            </div>
            {frameworkNames.length === 0 ? (
              <span className="text-xs text-muted-foreground">all frameworks selected at analysis time</span>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {frameworkNames.map((n) => (
                  <span key={n} className="rounded-full border border-primary/30 bg-primary/10 px-2 py-0.5 font-mono text-[11px] text-primary">
                    {n}
                  </span>
                ))}
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      <Card className="bg-card/70">
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">Metadata</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 gap-x-4 gap-y-3">
            <Field label="Type">{doc.doc_type}</Field>
            <Field label="Size">{formatBytes(doc.size_bytes)}</Field>
            <Field label="Extraction">{doc.extraction_method ?? "—"}</Field>
            <Field label="Format">{doc.file_ext || doc.content_type}</Field>
            <Field label="Pages">{doc.page_count ?? "—"}</Field>
            <Field label="Words">{doc.word_count ?? "—"}</Field>
            <div className="col-span-2 min-w-0">
              <div className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">SHA-256</div>
              <div className="mt-0.5 truncate font-mono text-xs" title={doc.sha256}>
                {doc.sha256.slice(0, 16)}…{doc.sha256.slice(-8)}
              </div>
            </div>
            <Field label="Uploaded">{formatDateTime(doc.created_at)}</Field>
            <Field label="Processed">{formatDateTime(doc.processed_at)}</Field>
            <div className="col-span-2 min-w-0">
              <div className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">Document ID</div>
              <div className="mt-0.5 truncate font-mono text-xs">{doc.id}</div>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

// ------------------------------------------------------------------ text

function TextTab({ orgId, documentId, active }: { orgId: string; documentId: string; active: boolean }) {
  const text = useDocumentText(orgId, documentId, active);

  if (text.isLoading) {
    return (
      <div className="space-y-3">
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-32 w-full" />
      </div>
    );
  }
  if (text.isError) {
    return (
      <div role="alert" className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
        {errorMessage(text.error, "Could not load extracted text")}
      </div>
    );
  }
  const pages = text.data?.pages ?? [];
  if (pages.length === 0) {
    return (
      <EmptyState
        title="No extracted text"
        description="Text is available once extraction finishes. Scans and images need an OCR engine."
      />
    );
  }
  return (
    <div className="space-y-3">
      <div className="font-mono text-[11px] text-muted-foreground">
        method: {text.data?.method ?? "—"} · {text.data?.word_count ?? "—"} words · {pages.length} page
        {pages.length === 1 ? "" : "s"}
      </div>
      {pages.map((p, i) => (
        <div key={`${p.page ?? "x"}-${i}`} className="overflow-hidden rounded-xl border bg-card/70">
          <div className="border-b bg-muted/30 px-3 py-1.5 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
            {p.page != null ? `page ${p.page}` : `section ${i + 1}`}
          </div>
          <pre className="max-h-96 overflow-auto whitespace-pre-wrap break-words p-3 font-mono text-xs leading-relaxed">
            {p.text || "(empty)"}
          </pre>
        </div>
      ))}
    </div>
  );
}

// ------------------------------------------------------------------ preview

function PreviewTab({ doc, orgId }: { doc: DocumentDetail; orgId: string }) {
  const ext = doc.file_ext.toLowerCase().replace(/^\./, "");
  const kind: "pdf" | "image" | "none" =
    ext === "pdf" ? "pdf" : ["png", "jpg", "jpeg"].includes(ext) ? "image" : "none";

  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState(false);

  useEffect(() => {
    if (kind === "none") return;
    let cancelled = false;
    let created: string | null = null;
    setUrl(null);
    setError(null);
    fetchDocumentBlobUrl(orgId, doc.id)
      .then((u) => {
        if (cancelled) {
          URL.revokeObjectURL(u);
          return;
        }
        created = u;
        setUrl(u);
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(errorMessage(e, "Could not load preview"));
      });
    return () => {
      cancelled = true;
      if (created) URL.revokeObjectURL(created);
    };
  }, [kind, orgId, doc.id]);

  if (kind === "none") {
    return (
      <EmptyState
        title="Preview isn't available for this format"
        description="DOCX files can't be rendered in the browser. Download the original to view it."
        action={
          <Button
            variant="outline"
            size="sm"
            disabled={downloading}
            onClick={async () => {
              setDownloading(true);
              try {
                await downloadDocument(orgId, doc.id, doc.filename);
              } finally {
                setDownloading(false);
              }
            }}
          >
            <Download /> Download {doc.filename}
          </Button>
        }
      />
    );
  }
  if (error) {
    return (
      <div role="alert" className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
        {error}
      </div>
    );
  }
  if (!url) return <Skeleton className="h-[40rem] w-full" />;

  return (
    <div className="overflow-hidden rounded-xl border bg-card/70">
      {kind === "pdf" ? (
        <iframe src={url} title={`Preview of ${doc.title}`} className="h-[44rem] w-full bg-background" />
      ) : (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={url} alt={`Preview of ${doc.title}`} className="mx-auto max-h-[44rem] w-auto max-w-full object-contain p-2" />
      )}
    </div>
  );
}
