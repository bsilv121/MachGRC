"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Download,
  ExternalLink,
  FileText,
  FileSearch,
  Layers,
  Loader2,
  RefreshCw,
  Search,
  Trash2,
  X,
} from "lucide-react";
import { EmptyState } from "@/components/console/page-header";
import { StatCard } from "@/components/console/stat-card";
import { StatusPill } from "@/components/console/status-pill";
import { Dropzone, isAcceptedFile, ACCEPTED_EXTENSIONS } from "@/components/console/dropzone";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label, Select } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { useOrgId } from "@/hooks/use-org-id";
import {
  downloadDocument,
  useDeleteDocument,
  useDocuments,
  useDocumentStats,
  useFrameworkCatalog,
  useReprocessDocument,
  useUploadDocument,
} from "@/hooks/use-machgrc";
import { useAuth } from "@/providers/auth-provider";
import { cn } from "@/lib/utils";
import type { DocStatus, DocumentItem, DocType } from "@/lib/machgrc-types";
import {
  DOC_TYPE_OPTIONS,
  EVIDENCE_DOC_TYPES,
  POLICY_DOC_TYPES,
  canImport,
  canReview,
  errorMessage,
  formatBytes,
  relativeTime,
} from "@/components/documents/utils";

const PAGE_SIZE = 20;

export type LibraryKind = "policy" | "evidence";

const KIND_CONFIG: Record<
  LibraryKind,
  { types: readonly DocType[]; noun: string; nounPlural: string; importTitle: string; importHelp: string; emptyHint: string }
> = {
  policy: {
    types: POLICY_DOC_TYPES,
    noun: "policy document",
    nounPlural: "policy & procedure documents",
    importTitle: "Import policies & procedures",
    importHelp:
      "Policies and procedures as PDF or DOCX (or scanned PNG/JPEG). MachGRC reads them, suggests which framework requirements they support, and a reviewer confirms every mapping.",
    emptyHint: "Drop a policy or procedure file above to start the analysis pipeline.",
  },
  evidence: {
    types: EVIDENCE_DOC_TYPES,
    noun: "evidence file",
    nounPlural: "evidence files",
    importTitle: "Import evidence files",
    importHelp:
      "Screenshots, exports, logs and reports as PDF, DOCX, PNG or JPEG. Images and scans go through OCR when an engine is available; a reviewer confirms every mapping before it counts as evidence.",
    emptyHint: "Drop an evidence file above (a screenshot, export or report) to start the analysis pipeline.",
  },
};

type QueueState = "queued" | "uploading" | "done" | "error";

interface QueueItem {
  key: number;
  name: string;
  size: number;
  state: QueueState;
  documentId?: string;
  docStatus?: DocStatus;
  error?: string;
}

const STATUS_FILTERS: { value: DocStatus; label: string }[] = [
  { value: "uploaded", label: "Queued" },
  { value: "processing", label: "Analyzing" },
  { value: "processed", label: "Analyzed" },
  { value: "needs_ocr", label: "Needs OCR" },
  { value: "failed", label: "Failed" },
];

export function DocumentLibrary({ kind }: { kind: LibraryKind }) {
  const cfg = KIND_CONFIG[kind];
  const typeOptions = DOC_TYPE_OPTIONS.filter((o) => (cfg.types as readonly string[]).includes(o.value));
  const orgId = useOrgId();
  const { userInfo } = useAuth();
  const role = userInfo?.role;
  const mayImport = canImport(role);
  const mayDelete = canReview(role);

  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [typeFilter, setTypeFilter] = useState("");
  const [page, setPage] = useState(1);

  const [frameworkIds, setFrameworkIds] = useState<string[]>([]);
  const [docType, setDocType] = useState<DocType>(cfg.types[0]);
  const [queue, setQueue] = useState<QueueItem[]>([]);
  const [uploading, setUploading] = useState(false);
  const queueKey = useRef(0);

  const [confirmDelete, setConfirmDelete] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const stats = useDocumentStats(orgId);
  const catalog = useFrameworkCatalog(orgId);
  const docs = useDocuments(orgId, {
    status: statusFilter || undefined,
    doc_type: typeFilter || cfg.types.join(","),
    search: search || undefined,
    page,
    page_size: PAGE_SIZE,
  });
  const upload = useUploadDocument(orgId);
  const reprocess = useReprocessDocument(orgId);
  const remove = useDeleteDocument(orgId);

  useEffect(() => {
    const t = setTimeout(() => {
      setSearch(searchInput.trim());
      setPage(1);
    }, 300);
    return () => clearTimeout(t);
  }, [searchInput]);

  const selectedFrameworks = useMemo(() => (catalog.data ?? []).filter((f) => f.selected), [catalog.data]);
  const noFrameworks = catalog.isSuccess && selectedFrameworks.length === 0;
  const docsById = useMemo(() => new Map((docs.data?.items ?? []).map((d) => [d.id, d])), [docs.data]);

  const toggleFramework = (id: string) =>
    setFrameworkIds((cur) => (cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id]));

  const patchQueue = (key: number, patch: Partial<QueueItem>) =>
    setQueue((q) => q.map((it) => (it.key === key ? { ...it, ...patch } : it)));

  const handleFiles = async (files: File[]) => {
    const entries: QueueItem[] = files.map((f) => {
      const ok = isAcceptedFile(f);
      return {
        key: queueKey.current++,
        name: f.name,
        size: f.size,
        state: ok ? "queued" : "error",
        error: ok ? undefined : `Unsupported file type. Accepted: ${ACCEPTED_EXTENSIONS.join(" ")}`,
      };
    });
    setQueue((q) => [...q, ...entries]);
    setUploading(true);
    try {
      for (let i = 0; i < files.length; i++) {
        const entry = entries[i];
        if (entry.state === "error") continue;
        patchQueue(entry.key, { state: "uploading" });
        try {
          const doc = await upload.mutateAsync({
            file: files[i],
            docType,
            frameworkIds: frameworkIds.length ? frameworkIds : undefined,
          });
          patchQueue(entry.key, { state: "done", documentId: doc.id, docStatus: doc.status });
        } catch (e) {
          patchQueue(entry.key, { state: "error", error: errorMessage(e, "Upload failed") });
        }
      }
    } finally {
      setUploading(false);
    }
  };

  const onDownload = async (d: DocumentItem) => {
    setActionError(null);
    setBusyId(d.id);
    try {
      await downloadDocument(orgId, d.id, d.filename);
    } catch (e) {
      setActionError(errorMessage(e, "Download failed"));
    } finally {
      setBusyId(null);
    }
  };

  const onReprocess = async (d: DocumentItem) => {
    setActionError(null);
    setBusyId(d.id);
    try {
      await reprocess.mutateAsync({ documentId: d.id });
    } catch (e) {
      setActionError(errorMessage(e, "Could not re-analyze document"));
    } finally {
      setBusyId(null);
    }
  };

  const onDelete = async (d: DocumentItem) => {
    setActionError(null);
    setBusyId(d.id);
    try {
      await remove.mutateAsync(d.id);
      setConfirmDelete(null);
    } catch (e) {
      setActionError(errorMessage(e, "Could not delete document"));
    } finally {
      setBusyId(null);
    }
  };

  const analyzing = (stats.data?.by_status.processing ?? 0) + (stats.data?.by_status.uploaded ?? 0);
  const filtersActive = !!(search || statusFilter || typeFilter);

  return (
    <div className="space-y-6">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label={kind === "policy" ? "Policy documents" : "Evidence files"}
          value={stats.isLoading ? "…" : cfg.types.reduce((n, ty) => n + (stats.data?.by_type[ty] ?? 0), 0)}
          hint="imported to this organization"
          icon={FileText}
          tone="primary"
        />
        <StatCard
          label="Analyzing"
          value={stats.isLoading ? "…" : analyzing}
          hint="extraction & mapping in progress"
          icon={Loader2}
          tone="info"
        />
        <StatCard
          label="Awaiting review"
          value={stats.isLoading ? "…" : stats.data?.mappings.suggested ?? 0}
          hint={
            <Link href="/mappings" className="hover:text-primary">
              suggested mappings →
            </Link>
          }
          icon={Layers}
          tone="warning"
        />
        <StatCard
          label="Confirmed"
          value={stats.isLoading ? "…" : stats.data?.mappings.confirmed ?? 0}
          hint="mappings accepted as evidence"
          icon={CheckCircle2}
          tone="success"
        />
      </div>
      {stats.isError && <ErrorLine message={errorMessage(stats.error, "Could not load statistics")} />}

      <Card className="bg-card/70">
        <CardHeader className="pb-3">
          <CardTitle className="text-base">{cfg.importTitle}</CardTitle>
          <CardDescription>{cfg.importHelp}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {noFrameworks && (
            <div className="flex items-start gap-3 rounded-lg border border-warning/30 bg-warning/10 p-3 text-sm">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
              <div>
                <span className="font-medium text-warning">No frameworks selected.</span>{" "}
                <span className="text-muted-foreground">
                  Mapping needs at least one framework to analyse against. You can still upload, but{" "}
                  <Link href="/assessments" className="text-primary underline-offset-4 hover:underline">
                    select frameworks on the Assessments page
                  </Link>{" "}
                  first to get suggestions.
                </span>
              </div>
            </div>
          )}

          {!mayImport ? (
            <div className="rounded-lg border border-dashed bg-muted/20 p-4 text-sm text-muted-foreground">
              Your role ({role ?? "unknown"}) can view {cfg.nounPlural} but cannot import them. Ask a compliance manager or
              control owner to upload.
            </div>
          ) : (
            <>
              <div className="grid gap-4 md:grid-cols-[1fr_14rem]">
                <div>
                  <Label>Map against</Label>
                  {catalog.isLoading ? (
                    <Skeleton className="h-8 w-64" />
                  ) : catalog.isError ? (
                    <ErrorLine message={errorMessage(catalog.error, "Could not load frameworks")} />
                  ) : selectedFrameworks.length === 0 ? (
                    <div className="text-xs text-muted-foreground">No selected frameworks.</div>
                  ) : (
                    <div className="flex flex-wrap items-center gap-1.5">
                      {selectedFrameworks.map((f) => {
                        const on = frameworkIds.includes(f.id);
                        return (
                          <button
                            key={f.id}
                            type="button"
                            aria-pressed={on}
                            onClick={() => toggleFramework(f.id)}
                            className={cn(
                              "rounded-full border px-2.5 py-1 font-mono text-xs transition-colors",
                              on
                                ? "border-primary/60 bg-primary/15 text-primary"
                                : "border-border bg-muted/30 text-muted-foreground hover:border-primary/40 hover:text-foreground"
                            )}
                          >
                            {f.name}
                            {f.version ? ` ${f.version}` : ""}
                          </button>
                        );
                      })}
                      <span className="ml-1 text-[11px] text-muted-foreground">
                        {frameworkIds.length === 0 ? "none picked = all selected frameworks" : `${frameworkIds.length} picked`}
                      </span>
                    </div>
                  )}
                </div>
                <div>
                  <Label htmlFor="doc-type-override">Document type</Label>
                  <Select
                    id="doc-type-override"
                    value={docType}
                    onChange={(e) => setDocType(e.target.value as DocType)}
                  >
                    {typeOptions.map((o) => (
                      <option key={o.value} value={o.value}>
                        {o.label}
                      </option>
                    ))}
                  </Select>
                </div>
              </div>

              <Dropzone onFiles={handleFiles} busy={uploading} disabled={!orgId} />
            </>
          )}

          {queue.length > 0 && (
            <div className="rounded-lg border bg-background/40">
              <div className="flex items-center justify-between border-b px-3 py-2">
                <span className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                  upload queue · {queue.length}
                </span>
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={uploading}
                  onClick={() => setQueue((q) => q.filter((it) => it.state === "queued" || it.state === "uploading"))}
                >
                  Clear finished
                </Button>
              </div>
              <ul className="divide-y">
                {queue.map((it) => (
                  <QueueRow key={it.key} item={it} live={it.documentId ? docsById.get(it.documentId)?.status : undefined} />
                ))}
              </ul>
            </div>
          )}
        </CardContent>
      </Card>

      <section className="space-y-3">
        <div className="flex flex-wrap items-end gap-3">
          <div className="relative min-w-[14rem] flex-1">
            <Label htmlFor="doc-search">Search</Label>
            <Search className="pointer-events-none absolute left-3 top-[2.1rem] h-4 w-4 text-muted-foreground" />
            <Input
              id="doc-search"
              className="pl-9"
              placeholder="Title or filename…"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
            />
          </div>
          <div className="w-44">
            <Label htmlFor="doc-status-filter">Status</Label>
            <Select
              id="doc-status-filter"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All statuses</option>
              {STATUS_FILTERS.map((s) => (
                <option key={s.value} value={s.value}>
                  {s.label}
                </option>
              ))}
            </Select>
          </div>
          <div className="w-40">
            <Label htmlFor="doc-type-filter">Type</Label>
            <Select
              id="doc-type-filter"
              value={typeFilter}
              onChange={(e) => {
                setTypeFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All types</option>
              {typeOptions.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </Select>
          </div>
        </div>

        {actionError && <ErrorLine message={actionError} onDismiss={() => setActionError(null)} />}

        {docs.isLoading ? (
          <div className="space-y-2 rounded-xl border bg-card/70 p-4">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-12 w-full" />
            ))}
          </div>
        ) : docs.isError ? (
          <ErrorLine message={errorMessage(docs.error, "Could not load documents")} />
        ) : docs.data && docs.data.items.length === 0 ? (
          <EmptyState
            icon={FileSearch}
            title={filtersActive ? "No documents match these filters" : `No ${cfg.nounPlural} imported yet`}
            description={
              filtersActive
                ? "Try clearing the search or filters."
                : mayImport
                  ? cfg.emptyHint
                  : "Files imported by your team will show up here."
            }
          />
        ) : (
          docs.data && (
            <div className="overflow-hidden rounded-xl border bg-card/70">
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="border-b bg-muted/30 text-left font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                      <th className="px-4 py-2.5 font-medium">Title</th>
                      <th className="px-3 py-2.5 font-medium">Type</th>
                      <th className="px-3 py-2.5 font-medium">Status</th>
                      <th className="px-3 py-2.5 text-right font-medium">Pages / words</th>
                      <th className="px-3 py-2.5 font-medium">Mappings</th>
                      <th className="px-3 py-2.5 font-medium">Imported</th>
                      <th className="px-4 py-2.5 text-right font-medium">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y">
                    {docs.data.items.map((d) => {
                      const rowBusy = busyId === d.id;
                      const confirming = confirmDelete === d.id;
                      return (
                        <tr key={d.id} className="align-top transition-colors hover:bg-muted/20">
                          <td className="max-w-[22rem] px-4 py-3">
                            <Link href={`/documents/${d.id}`} className="font-medium hover:text-primary">
                              {d.title}
                            </Link>
                            <div className="mt-0.5 truncate font-mono text-[11px] text-muted-foreground">
                              {d.filename} · {formatBytes(d.size_bytes)}
                            </div>
                            {d.extraction_error && (d.status === "needs_ocr" || d.status === "failed") && (
                              <div className="mt-1 line-clamp-2 text-[11px] text-warning">{d.extraction_error}</div>
                            )}
                          </td>
                          <td className="px-3 py-3">
                            <StatusPill status={d.doc_type} />
                          </td>
                          <td className="px-3 py-3">
                            <StatusPill status={d.status} />
                          </td>
                          <td className="px-3 py-3 text-right font-mono text-xs tabular-nums text-muted-foreground">
                            {d.page_count ?? "—"} / {d.word_count ?? "—"}
                          </td>
                          <td className="px-3 py-3 font-mono text-xs tabular-nums">
                            <span className="text-primary" title="suggested">
                              {d.mapping_counts.suggested}
                            </span>
                            <span className="text-muted-foreground"> / </span>
                            <span className="text-success" title="confirmed">
                              {d.mapping_counts.confirmed}
                            </span>
                          </td>
                          <td
                            className="whitespace-nowrap px-3 py-3 font-mono text-xs text-muted-foreground"
                            title={new Date(d.created_at).toLocaleString()}
                          >
                            {relativeTime(d.created_at)}
                          </td>
                          <td className="px-4 py-3">
                            {confirming ? (
                              <div className="flex items-center justify-end gap-1.5 text-xs">
                                <span className="text-danger">Delete?</span>
                                <Button
                                  size="sm"
                                  variant="destructive"
                                  disabled={rowBusy}
                                  onClick={() => onDelete(d)}
                                >
                                  {rowBusy ? <Loader2 className="animate-spin" /> : "Yes"}
                                </Button>
                                <Button size="sm" variant="ghost" disabled={rowBusy} onClick={() => setConfirmDelete(null)}>
                                  No
                                </Button>
                              </div>
                            ) : (
                              <div className="flex items-center justify-end gap-0.5">
                                <Button asChild size="icon" variant="ghost" aria-label={`Open ${d.title}`} title="Open">
                                  <Link href={`/documents/${d.id}`}>
                                    <ExternalLink />
                                  </Link>
                                </Button>
                                <Button
                                  size="icon"
                                  variant="ghost"
                                  aria-label={`Download ${d.filename}`}
                                  title="Download"
                                  disabled={rowBusy}
                                  onClick={() => onDownload(d)}
                                >
                                  <Download />
                                </Button>
                                {mayImport && (
                                  <Button
                                    size="icon"
                                    variant="ghost"
                                    aria-label={`Re-analyze ${d.title}`}
                                    title="Re-analyze"
                                    disabled={rowBusy || d.status === "processing" || d.status === "uploaded"}
                                    onClick={() => onReprocess(d)}
                                  >
                                    <RefreshCw className={cn(rowBusy && "animate-spin")} />
                                  </Button>
                                )}
                                {mayDelete && (
                                  <Button
                                    size="icon"
                                    variant="ghost"
                                    aria-label={`Delete ${d.title}`}
                                    title="Delete"
                                    className="hover:text-danger"
                                    disabled={rowBusy}
                                    onClick={() => setConfirmDelete(d.id)}
                                  >
                                    <Trash2 />
                                  </Button>
                                )}
                              </div>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
              <div className="flex items-center justify-between border-t px-4 py-2.5 text-xs text-muted-foreground">
                <span className="font-mono tabular-nums">
                  {docs.data.total} file{docs.data.total === 1 ? "" : "s"} · page {docs.data.page} of{" "}
                  {Math.max(1, docs.data.total_pages)}
                </span>
                <div className="flex items-center gap-1">
                  <Button
                    size="icon"
                    variant="ghost"
                    aria-label="Previous page"
                    disabled={page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    <ChevronLeft />
                  </Button>
                  <Button
                    size="icon"
                    variant="ghost"
                    aria-label="Next page"
                    disabled={page >= docs.data.total_pages}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    <ChevronRight />
                  </Button>
                </div>
              </div>
            </div>
          )
        )}
      </section>
    </div>
  );
}

function QueueRow({ item, live }: { item: QueueItem; live?: DocStatus }) {
  const docStatus = live ?? item.docStatus;
  return (
    <li className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-sm">
      <div className="min-w-0">
        <div className="truncate font-mono text-xs">{item.name}</div>
        <div className="font-mono text-[10px] text-muted-foreground">{formatBytes(item.size)}</div>
        {item.state === "error" && item.error && <div className="mt-0.5 text-xs text-danger">{item.error}</div>}
      </div>
      <div className="flex items-center gap-2">
        {item.state === "queued" && <StatusPill status="pending" label="Queued" />}
        {item.state === "uploading" && (
          <span className="flex items-center gap-1.5 font-mono text-[11px] text-info">
            <Loader2 className="h-3 w-3 animate-spin" /> uploading
          </span>
        )}
        {item.state === "done" && docStatus && <StatusPill status={docStatus} />}
        {item.state === "done" && item.documentId && (
          <Link href={`/documents/${item.documentId}`} className="text-xs text-primary hover:underline">
            open
          </Link>
        )}
        {item.state === "error" && (
          <span className="inline-flex items-center gap-1 text-xs text-danger">
            <X className="h-3 w-3" /> failed
          </span>
        )}
      </div>
    </li>
  );
}

function ErrorLine({ message, onDismiss }: { message: string; onDismiss?: () => void }) {
  return (
    <div
      role="alert"
      className="flex items-start justify-between gap-3 rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger"
    >
      <span>{message}</span>
      {onDismiss && (
        <button type="button" aria-label="Dismiss error" onClick={onDismiss} className="shrink-0 opacity-70 hover:opacity-100">
          <X className="h-4 w-4" />
        </button>
      )}
    </div>
  );
}
