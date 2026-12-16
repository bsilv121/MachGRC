"use client";

import { useCallback } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { FileText, FolderInput } from "lucide-react";
import { cn } from "@/lib/utils";
import { useDocumentStats } from "@/hooks/use-machgrc";
import { useOrgId } from "@/hooks/use-org-id";
import { DocumentLibrary, type LibraryKind } from "@/components/documents/document-library";
import { EVIDENCE_DOC_TYPES, POLICY_DOC_TYPES } from "@/components/documents/utils";

/**
 * Hosts a page's existing records next to the imported-document library.
 * The active tab lives in the URL (`?tab=documents`) so links and the back button work.
 * Must be rendered inside <Suspense> because it reads the search params.
 */
export function LibraryTabs({
  kind,
  recordsLabel,
  records,
}: {
  kind: LibraryKind;
  recordsLabel: string;
  records: React.ReactNode;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const orgId = useOrgId();
  const stats = useDocumentStats(orgId);

  const active = params.get("tab") === "documents" ? "documents" : "records";
  const types = kind === "policy" ? POLICY_DOC_TYPES : EVIDENCE_DOC_TYPES;
  const importedCount = types.reduce((n, t) => n + (stats.data?.by_type[t] ?? 0), 0);

  const select = useCallback(
    (tab: "records" | "documents") => {
      const next = new URLSearchParams(params.toString());
      if (tab === "documents") next.set("tab", "documents");
      else next.delete("tab");
      const qs = next.toString();
      router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
    },
    [params, pathname, router]
  );

  const tabs = [
    { id: "records" as const, label: recordsLabel, icon: FileText, count: undefined as number | undefined },
    {
      id: "documents" as const,
      label: kind === "policy" ? "Imported policies & procedures" : "Imported evidence files",
      icon: FolderInput,
      count: importedCount,
    },
  ];

  return (
    <div className="space-y-6">
      <div role="tablist" aria-label="View" className="inline-flex rounded-lg border bg-card/60 p-1">
        {tabs.map((t) => (
          <button
            key={t.id}
            role="tab"
            type="button"
            aria-selected={active === t.id}
            onClick={() => select(t.id)}
            className={cn(
              "flex items-center gap-2 rounded-md px-3 py-1.5 text-sm transition-colors",
              active === t.id
                ? "bg-primary/15 font-medium text-primary"
                : "text-muted-foreground hover:text-foreground"
            )}
          >
            <t.icon className="h-4 w-4" />
            {t.label}
            {t.count !== undefined && t.count > 0 && (
              <span className="rounded-full bg-muted px-1.5 font-mono text-[10px] tabular-nums">{t.count}</span>
            )}
          </button>
        ))}
      </div>

      {active === "documents" ? <DocumentLibrary kind={kind} /> : records}
    </div>
  );
}
