"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import api from "@/lib/api";
import type {
  AssessmentResponse,
  AssessmentUpdate,
  ComplianceOverview,
  Deliverable,
  DeliverableCreate,
  DeliverableKindInfo,
  DocumentDetail,
  DocumentItem,
  DocumentMapping,
  DocumentStats,
  DocumentText,
  FrameworkCatalogItem,
  FrameworkScore,
  FrameworkSelectionResult,
  Paginated,
  PoamItem,
  PoamUpdate,
  SystemProfile,
} from "@/lib/machgrc-types";

const base = (orgId: string) => `/organizations/${orgId}`;

function qs(params: Record<string, string | number | boolean | undefined | null>) {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}

// ---------------------------------------------------------------- compliance overview / frameworks

export function useComplianceOverview(orgId: string) {
  return useQuery({
    queryKey: ["compliance-overview", orgId],
    queryFn: () => api.get<ComplianceOverview>(`${base(orgId)}/compliance/overview`),
    enabled: !!orgId,
    refetchInterval: 15_000,
  });
}

export function useFrameworkCatalog(orgId: string) {
  return useQuery({
    queryKey: ["framework-catalog", orgId],
    queryFn: () => api.get<FrameworkCatalogItem[]>(`${base(orgId)}/compliance/frameworks`),
    enabled: !!orgId,
  });
}

export function useSetFrameworkSelection(orgId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { frameworkId: string; selected: boolean; provisionControls?: boolean }) =>
      api.put<FrameworkSelectionResult>(`${base(orgId)}/compliance/frameworks/${v.frameworkId}`, {
        selected: v.selected,
        provision_controls: v.provisionControls ?? true,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["framework-catalog", orgId] });
      qc.invalidateQueries({ queryKey: ["compliance-overview", orgId] });
      qc.invalidateQueries({ queryKey: ["controls", orgId] });
      qc.invalidateQueries({ queryKey: ["control-stats", orgId] });
    },
  });
}

// ---------------------------------------------------------------- assessment / scoring

export function useAssessment(orgId: string, frameworkId: string, includeSuggestions = false) {
  return useQuery({
    queryKey: ["assessment", orgId, frameworkId, includeSuggestions],
    queryFn: () =>
      api.get<AssessmentResponse>(
        `${base(orgId)}/compliance/frameworks/${frameworkId}/assessment${qs({ include_suggestions: includeSuggestions })}`
      ),
    enabled: !!orgId && !!frameworkId,
  });
}

export function useFrameworkScore(orgId: string, frameworkId: string, includeSuggestions = false) {
  return useQuery({
    queryKey: ["score", orgId, frameworkId, includeSuggestions],
    queryFn: () =>
      api.get<FrameworkScore>(
        `${base(orgId)}/compliance/frameworks/${frameworkId}/score${qs({ include_suggestions: includeSuggestions })}`
      ),
    enabled: !!orgId && !!frameworkId,
  });
}

function useInvalidateAssessment(orgId: string) {
  const qc = useQueryClient();
  return () => {
    qc.invalidateQueries({ queryKey: ["assessment", orgId] });
    qc.invalidateQueries({ queryKey: ["score", orgId] });
    qc.invalidateQueries({ queryKey: ["compliance-overview", orgId] });
    qc.invalidateQueries({ queryKey: ["framework-catalog", orgId] });
    qc.invalidateQueries({ queryKey: ["poam", orgId] });
  };
}

export function useUpdateRequirement(orgId: string, frameworkId: string) {
  const invalidate = useInvalidateAssessment(orgId);
  return useMutation({
    mutationFn: (v: { requirementId: string; data: AssessmentUpdate }) =>
      api.put(`${base(orgId)}/compliance/frameworks/${frameworkId}/requirements/${v.requirementId}`, v.data),
    onSuccess: invalidate,
  });
}

export function useAcceptSuggestions(orgId: string, frameworkId: string) {
  const invalidate = useInvalidateAssessment(orgId);
  return useMutation({
    mutationFn: () =>
      api.post<{ message: string }>(`${base(orgId)}/compliance/frameworks/${frameworkId}/accept-suggestions`),
    onSuccess: invalidate,
  });
}

// ---------------------------------------------------------------- POA&M

export function usePoam(
  orgId: string,
  frameworkId: string,
  opts: { includeSuggestions?: boolean; includeUnassessed?: boolean; enabled?: boolean } = {}
) {
  return useQuery({
    queryKey: ["poam", orgId, frameworkId, !!opts.includeSuggestions, !!opts.includeUnassessed],
    queryFn: () =>
      api.get<{ framework_id: string; items: PoamItem[] }>(
        `${base(orgId)}/compliance/frameworks/${frameworkId}/poam${qs({
          include_suggestions: opts.includeSuggestions,
          include_unassessed: opts.includeUnassessed,
        })}`
      ),
    enabled: !!orgId && !!frameworkId && (opts.enabled ?? true),
    retry: false, // a 409 (Level 1 / nothing to do) is a meaningful answer, not a transient failure
  });
}

export function useUpdatePoamItem(orgId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { itemId: string; data: PoamUpdate }) =>
      api.patch(`${base(orgId)}/compliance/poam/${v.itemId}`, v.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["poam", orgId] }),
  });
}

// ---------------------------------------------------------------- system profile

export function useSystemProfile(orgId: string) {
  return useQuery({
    queryKey: ["system-profile", orgId],
    queryFn: () => api.get<SystemProfile>(`${base(orgId)}/compliance/system-profile`),
    enabled: !!orgId,
  });
}

export function useSaveSystemProfile(orgId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: SystemProfile) => api.put<SystemProfile>(`${base(orgId)}/compliance/system-profile`, data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["system-profile", orgId] }),
  });
}

// ---------------------------------------------------------------- documents

const ACTIVE_DOC = new Set(["uploaded", "processing"]);

export function useDocuments(
  orgId: string,
  params: { status?: string; doc_type?: string; search?: string; page?: number; page_size?: number } = {}
) {
  return useQuery({
    queryKey: ["documents", orgId, params],
    queryFn: () => api.get<Paginated<DocumentItem>>(`${base(orgId)}/documents${qs(params)}`),
    enabled: !!orgId,
    // keep polling while anything is still being analyzed
    refetchInterval: (q) => (q.state.data?.items.some((d) => ACTIVE_DOC.has(d.status)) ? 2000 : false),
  });
}

export function useDocument(orgId: string, documentId: string) {
  return useQuery({
    queryKey: ["document", orgId, documentId],
    queryFn: () => api.get<DocumentDetail>(`${base(orgId)}/documents/${documentId}`),
    enabled: !!orgId && !!documentId,
    refetchInterval: (q) => (q.state.data && ACTIVE_DOC.has(q.state.data.status) ? 1500 : false),
  });
}

export function useDocumentText(orgId: string, documentId: string, enabled = true) {
  return useQuery({
    queryKey: ["document-text", orgId, documentId],
    queryFn: () => api.get<DocumentText>(`${base(orgId)}/documents/${documentId}/text`),
    enabled: !!orgId && !!documentId && enabled,
  });
}

export function useDocumentMappings(orgId: string, documentId: string) {
  return useQuery({
    queryKey: ["document-mappings", orgId, documentId],
    queryFn: () => api.get<DocumentMapping[]>(`${base(orgId)}/documents/${documentId}/mappings`),
    enabled: !!orgId && !!documentId,
  });
}

export function useDocumentStats(orgId: string) {
  return useQuery({
    queryKey: ["document-stats", orgId],
    queryFn: () => api.get<DocumentStats>(`${base(orgId)}/documents/stats`),
    enabled: !!orgId,
    refetchInterval: 10_000,
  });
}

function useInvalidateDocuments(orgId: string) {
  const qc = useQueryClient();
  return () => {
    for (const key of ["documents", "document", "document-mappings", "document-stats", "mappings"]) {
      qc.invalidateQueries({ queryKey: [key, orgId] });
    }
    qc.invalidateQueries({ queryKey: ["compliance-overview", orgId] });
    qc.invalidateQueries({ queryKey: ["assessment", orgId] });
    qc.invalidateQueries({ queryKey: ["score", orgId] });
    qc.invalidateQueries({ queryKey: ["evidence", orgId] });
  };
}

export function useUploadDocument(orgId: string) {
  const invalidate = useInvalidateDocuments(orgId);
  return useMutation({
    mutationFn: (v: { file: File; docType?: string; title?: string; frameworkIds?: string[] }) =>
      api.upload<DocumentDetail>(`${base(orgId)}/documents`, v.file, {
        doc_type: v.docType,
        title: v.title,
        framework_ids: v.frameworkIds?.length ? v.frameworkIds.join(",") : undefined,
      }),
    onSuccess: invalidate,
  });
}

export function useUpdateDocument(orgId: string) {
  const invalidate = useInvalidateDocuments(orgId);
  return useMutation({
    mutationFn: (v: { documentId: string; data: { title?: string; doc_type?: string } }) =>
      api.patch<DocumentDetail>(`${base(orgId)}/documents/${v.documentId}`, v.data),
    onSuccess: invalidate,
  });
}

export function useReprocessDocument(orgId: string) {
  const invalidate = useInvalidateDocuments(orgId);
  return useMutation({
    mutationFn: (v: { documentId: string; frameworkIds?: string[] }) =>
      api.post<DocumentDetail>(
        `${base(orgId)}/documents/${v.documentId}/reprocess`,
        v.frameworkIds ? { framework_ids: v.frameworkIds } : {}
      ),
    onSuccess: invalidate,
  });
}

export function useDeleteDocument(orgId: string) {
  const invalidate = useInvalidateDocuments(orgId);
  return useMutation({
    mutationFn: (documentId: string) => api.delete(`${base(orgId)}/documents/${documentId}`),
    onSuccess: invalidate,
  });
}

export function downloadDocument(orgId: string, documentId: string, filename?: string) {
  return api.download(`${base(orgId)}/documents/${documentId}/download`, filename);
}

/** Authenticated blob for inline previews (PDF / images). Revoke the URL when done. */
export async function fetchDocumentBlobUrl(orgId: string, documentId: string): Promise<string> {
  const { blob } = await api.blob(`${base(orgId)}/documents/${documentId}/download?inline=true`);
  return URL.createObjectURL(blob);
}

// ---------------------------------------------------------------- mappings

export function useMappings(
  orgId: string,
  params: {
    status?: string;
    document_id?: string;
    framework_id?: string;
    requirement_id?: string;
    min_score?: number;
    page?: number;
    page_size?: number;
  } = {}
) {
  return useQuery({
    queryKey: ["mappings", orgId, params],
    queryFn: () => api.get<Paginated<DocumentMapping>>(`${base(orgId)}/mappings${qs(params)}`),
    enabled: !!orgId,
  });
}

export function useReviewMapping(orgId: string) {
  const invalidate = useInvalidateDocuments(orgId);
  return useMutation({
    mutationFn: (v: { mappingId: string; action: "confirm" | "reject" | "reset"; controlId?: string }) =>
      api.patch<DocumentMapping>(`${base(orgId)}/mappings/${v.mappingId}`, {
        action: v.action,
        control_id: v.controlId,
      }),
    onSuccess: invalidate,
  });
}

export function useBulkReviewMappings(orgId: string) {
  const invalidate = useInvalidateDocuments(orgId);
  return useMutation({
    mutationFn: (v: {
      action: "confirm" | "reject";
      mappingIds?: string[];
      minScore?: number;
      documentId?: string;
      frameworkId?: string;
    }) =>
      api.post<{ message: string }>(`${base(orgId)}/mappings/bulk`, {
        action: v.action,
        mapping_ids: v.mappingIds,
        min_score: v.minScore,
        document_id: v.documentId,
        framework_id: v.frameworkId,
      }),
    onSuccess: invalidate,
  });
}

export function useCreateManualMapping(orgId: string) {
  const invalidate = useInvalidateDocuments(orgId);
  return useMutation({
    mutationFn: (v: { documentId: string; requirementId: string; controlId?: string; note?: string }) =>
      api.post<DocumentMapping>(`${base(orgId)}/mappings`, {
        document_id: v.documentId,
        requirement_id: v.requirementId,
        control_id: v.controlId,
        note: v.note,
      }),
    onSuccess: invalidate,
  });
}

// ---------------------------------------------------------------- deliverables

export function useDeliverableKinds(orgId: string) {
  return useQuery({
    queryKey: ["deliverable-kinds", orgId],
    queryFn: () => api.get<DeliverableKindInfo[]>(`${base(orgId)}/deliverables/kinds`),
    enabled: !!orgId,
    staleTime: Infinity,
  });
}

export function useDeliverables(orgId: string, kind?: string) {
  return useQuery({
    queryKey: ["deliverables", orgId, kind],
    queryFn: () => api.get<Paginated<Deliverable>>(`${base(orgId)}/deliverables${qs({ kind, page_size: 100 })}`),
    enabled: !!orgId,
  });
}

export function useGenerateDeliverable(orgId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (data: DeliverableCreate) => api.post<Deliverable>(`${base(orgId)}/deliverables`, data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["deliverables", orgId] });
      qc.invalidateQueries({ queryKey: ["poam", orgId] });
    },
  });
}

export function useDeleteDeliverable(orgId: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.delete(`${base(orgId)}/deliverables/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["deliverables", orgId] }),
  });
}

export function downloadDeliverable(orgId: string, id: string, filename?: string) {
  return api.download(`${base(orgId)}/deliverables/${id}/download`, filename);
}
