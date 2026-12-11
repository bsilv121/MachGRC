"use client";

import { useEffect, useMemo, useState } from "react";
import { CheckCheck, ChevronLeft, ChevronRight, Inbox, Loader2, ShieldAlert, X } from "lucide-react";
import { PageHeader, EmptyState } from "@/components/console/page-header";
import { Button } from "@/components/ui/button";
import { Label, Select } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { MappingCard, type ReviewAction } from "@/components/documents/mapping-card";
import { canReview, errorMessage } from "@/components/documents/utils";
import { useOrgId } from "@/hooks/use-org-id";
import {
  useBulkReviewMappings,
  useDocumentStats,
  useFrameworkCatalog,
  useMappings,
  useReviewMapping,
} from "@/hooks/use-machgrc";
import { useAuth } from "@/providers/auth-provider";
import api from "@/lib/api";
import type { DocumentMapping, MappingStatus, Paginated } from "@/lib/machgrc-types";

const PAGE_SIZE = 25;
const DEFAULT_CONFIRM_THRESHOLD = 0.6;
const REJECT_BELOW = 0.3;

const MIN_SCORE_OPTIONS = [
  { value: "", label: "Any score" },
  { value: "0.4", label: "≥ 40%" },
  { value: "0.6", label: "≥ 60%" },
  { value: "0.8", label: "≥ 80%" },
];

type BulkIntent = "confirm" | "reject" | null;

/** Collect ids of suggested mappings scoring below `threshold` (the list is ordered by score, high → low). */
async function collectLowScoreIds(orgId: string, frameworkId: string, threshold: number): Promise<string[]> {
  const fetchPage = (page: number) => {
    const sp = new URLSearchParams({ status: "suggested", page: String(page), page_size: "200" });
    if (frameworkId) sp.set("framework_id", frameworkId);
    return api.get<Paginated<DocumentMapping>>(`/organizations/${orgId}/mappings?${sp.toString()}`);
  };
  const first = await fetchPage(1);
  const ids: string[] = [];
  for (let p = first.total_pages; p >= 1; p--) {
    const res = p === 1 ? first : await fetchPage(p);
    const low = res.items.filter((m) => m.score < threshold).map((m) => m.id);
    if (low.length === 0) break;
    ids.push(...low);
  }
  return ids;
}

export default function MappingQueuePage() {
  const orgId = useOrgId();
  const { userInfo } = useAuth();
  const mayReview = canReview(userInfo?.role);

  const [status, setStatus] = useState<MappingStatus>("suggested");
  const [frameworkId, setFrameworkId] = useState("");
  const [minScore, setMinScore] = useState("");
  const [page, setPage] = useState(1);
  const [intent, setIntent] = useState<BulkIntent>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [working, setWorking] = useState(false);

  const catalog = useFrameworkCatalog(orgId);
  const stats = useDocumentStats(orgId);
  const review = useReviewMapping(orgId);
  const bulk = useBulkReviewMappings(orgId);

  const confirmThreshold = minScore ? Number(minScore) : DEFAULT_CONFIRM_THRESHOLD;
  const confirmPct = Math.round(confirmThreshold * 100);
  const rejectPct = Math.round(REJECT_BELOW * 100);
  const frameworkParam = frameworkId || undefined;

  const list = useMappings(orgId, {
    status,
    framework_id: frameworkParam,
    min_score: minScore ? Number(minScore) : undefined,
    page,
    page_size: PAGE_SIZE,
  });

  // Counts that drive the bulk-action confirm step (only needed on the "suggested" tab)
  const bulkOrg = status === "suggested" ? orgId : "";
  const confirmCount = useMappings(bulkOrg, {
    status: "suggested",
    framework_id: frameworkParam,
    min_score: confirmThreshold,
    page_size: 1,
  });
  const suggestedCount = useMappings(bulkOrg, { status: "suggested", framework_id: frameworkParam, page_size: 1 });
  const keepCount = useMappings(bulkOrg, {
    status: "suggested",
    framework_id: frameworkParam,
    min_score: REJECT_BELOW,
    page_size: 1,
  });

  const selectedFrameworks = useMemo(() => (catalog.data ?? []).filter((f) => f.selected), [catalog.data]);
  const toConfirm = confirmCount.data?.total ?? 0;
  const toReject = Math.max(0, (suggestedCount.data?.total ?? 0) - (keepCount.data?.total ?? 0));
  const countsReady = confirmCount.isSuccess && suggestedCount.isSuccess && keepCount.isSuccess;

  const totalPages = list.data?.total_pages ?? 1;
  useEffect(() => {
    if (list.data && page > Math.max(1, list.data.total_pages)) setPage(Math.max(1, list.data.total_pages));
  }, [list.data, page]);

  const resetTransient = () => {
    setIntent(null);
    setError(null);
    setNotice(null);
  };

  const onReview = async (mappingId: string, action: ReviewAction) => {
    setError(null);
    setNotice(null);
    try {
      await review.mutateAsync({ mappingId, action });
    } catch (e) {
      setError(errorMessage(e, `Could not ${action} mapping`));
    }
  };

  const runBulk = async () => {
    if (!intent) return;
    setError(null);
    setNotice(null);
    setWorking(true);
    try {
      if (intent === "confirm") {
        const res = await bulk.mutateAsync({
          action: "confirm",
          minScore: confirmThreshold,
          frameworkId: frameworkParam,
        });
        setNotice(res.message);
      } else {
        const ids = await collectLowScoreIds(orgId, frameworkId, REJECT_BELOW);
        if (ids.length === 0) {
          setNotice(`No suggestions scoring below ${rejectPct}%.`);
        } else {
          const res = await bulk.mutateAsync({ action: "reject", mappingIds: ids, frameworkId: frameworkParam });
          setNotice(res.message);
        }
      }
      setIntent(null);
    } catch (e) {
      setError(errorMessage(e, "Bulk review failed"));
    } finally {
      setWorking(false);
    }
  };

  const items = list.data?.items ?? [];
  const affected = intent === "confirm" ? toConfirm : toReject;
  const fwLabel = frameworkId
    ? (selectedFrameworks.find((f) => f.id === frameworkId)?.name ?? "the selected framework")
    : "all frameworks";

  return (
    <div className="space-y-5">
      <PageHeader
        eyebrow="review console"
        title="Mapping queue"
        description="Every document is matched against framework requirements. Review the suggestions here — confirm the ones that really support a requirement, reject the rest."
      />

      <div className="flex items-start gap-3 rounded-xl border border-primary/20 bg-primary/5 p-3 text-sm">
        <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
        <div>
          <span className="font-medium text-primary">Suggestions are not evidence until you confirm them.</span>{" "}
          <span className="text-muted-foreground">
            Confirming creates an evidence record on the control; rejecting keeps it out of every score and report.
          </span>
        </div>
      </div>

      <div className="flex flex-wrap items-end justify-between gap-3">
        <Tabs
          value={status}
          onValueChange={(v) => {
            setStatus(v as MappingStatus);
            setPage(1);
            resetTransient();
          }}
        >
          <TabsList>
            <TabsTrigger value="suggested">
              Suggested
              <span className="ml-1.5 font-mono text-[10px] opacity-70">{stats.data?.mappings.suggested ?? "·"}</span>
            </TabsTrigger>
            <TabsTrigger value="confirmed">
              Confirmed
              <span className="ml-1.5 font-mono text-[10px] opacity-70">{stats.data?.mappings.confirmed ?? "·"}</span>
            </TabsTrigger>
            <TabsTrigger value="rejected">
              Rejected
              <span className="ml-1.5 font-mono text-[10px] opacity-70">{stats.data?.mappings.rejected ?? "·"}</span>
            </TabsTrigger>
          </TabsList>
        </Tabs>

        <div className="flex flex-wrap items-end gap-3">
          <div className="w-52">
            <Label htmlFor="q-framework">Framework</Label>
            <Select
              id="q-framework"
              value={frameworkId}
              onChange={(e) => {
                setFrameworkId(e.target.value);
                setPage(1);
                resetTransient();
              }}
            >
              <option value="">All frameworks</option>
              {selectedFrameworks.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.name} {f.version}
                </option>
              ))}
            </Select>
          </div>
          <div className="w-36">
            <Label htmlFor="q-min-score">Min score</Label>
            <Select
              id="q-min-score"
              value={minScore}
              onChange={(e) => {
                setMinScore(e.target.value);
                setPage(1);
                resetTransient();
              }}
            >
              {MIN_SCORE_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </Select>
          </div>
        </div>
      </div>

      {status === "suggested" && mayReview && (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <Button
              size="sm"
              variant="outline"
              disabled={working || (countsReady && toConfirm === 0)}
              onClick={() => setIntent("confirm")}
            >
              <CheckCheck /> Confirm all ≥ {confirmPct}%
              {countsReady && <span className="font-mono text-[10px] opacity-70">({toConfirm})</span>}
            </Button>
            <Button
              size="sm"
              variant="outline"
              className="hover:text-danger"
              disabled={working || (countsReady && toReject === 0)}
              onClick={() => setIntent("reject")}
            >
              <X /> Reject all &lt; {rejectPct}%
              {countsReady && <span className="font-mono text-[10px] opacity-70">({toReject})</span>}
            </Button>
          </div>

          {intent && (
            <div
              role="alertdialog"
              aria-label="Confirm bulk review"
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-warning/30 bg-warning/10 p-3 text-sm"
            >
              <span>
                {intent === "confirm" ? "Confirm" : "Reject"}{" "}
                <span className="font-mono font-semibold tabular-nums">{countsReady ? affected : "…"}</span> suggested
                mapping{affected === 1 ? "" : "s"} scoring{" "}
                {intent === "confirm" ? `≥ ${confirmPct}%` : `below ${rejectPct}%`} across {fwLabel}?
                {intent === "confirm" && (
                  <span className="text-muted-foreground"> Each one becomes an evidence record on its control.</span>
                )}
              </span>
              <div className="flex items-center gap-2">
                <Button
                  size="sm"
                  variant={intent === "reject" ? "destructive" : "default"}
                  disabled={working || !countsReady || affected === 0}
                  onClick={runBulk}
                >
                  {working && <Loader2 className="animate-spin" />}
                  {intent === "confirm" ? "Confirm them" : "Reject them"}
                </Button>
                <Button size="sm" variant="ghost" disabled={working} onClick={() => setIntent(null)}>
                  Cancel
                </Button>
              </div>
            </div>
          )}
        </div>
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

      {list.isLoading ? (
        <div className="space-y-3">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-40 w-full" />
          ))}
        </div>
      ) : list.isError ? (
        <div role="alert" className="rounded-lg border border-danger/30 bg-danger/10 px-3 py-2 text-sm text-danger">
          {errorMessage(list.error, "Could not load mappings")}
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          icon={Inbox}
          title={status === "suggested" ? "Queue is clear" : `No ${status} mappings`}
          description={
            status === "suggested"
              ? minScore || frameworkId
                ? "No suggestions match these filters. Loosen the filters to see everything still waiting."
                : "Nothing is waiting for review. New suggestions appear after documents are analyzed."
              : "Nothing here with the current filters."
          }
        />
      ) : (
        <div className="space-y-2">
          <div className="font-mono text-[11px] text-muted-foreground">
            {list.data?.total} mapping{list.data?.total === 1 ? "" : "s"} · sorted by score
          </div>
          {items.map((m) => (
            <MappingCard
              key={m.id}
              mapping={m}
              showDocument
              canReview={mayReview}
              pending={review.isPending && review.variables?.mappingId === m.id}
              onReview={onReview}
            />
          ))}
          <div className="flex items-center justify-between pt-2 text-xs text-muted-foreground">
            <span className="font-mono tabular-nums">
              page {list.data?.page ?? page} of {Math.max(1, totalPages)}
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
                disabled={page >= totalPages}
                onClick={() => setPage((p) => p + 1)}
              >
                <ChevronRight />
              </Button>
            </div>
          </div>
        </div>
      )}

      {!mayReview && (
        <p className="text-xs text-muted-foreground">
          Your role can view mappings but not confirm or reject them. Ask a compliance manager to review.
        </p>
      )}
    </div>
  );
}
