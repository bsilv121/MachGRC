export const IMPORT_ROLES = ["super_admin", "admin", "compliance_manager", "control_owner"];
export const REVIEW_ROLES = ["super_admin", "admin", "compliance_manager"];

export function canImport(role: string | undefined | null): boolean {
  return !!role && IMPORT_ROLES.includes(role);
}

export function canReview(role: string | undefined | null): boolean {
  return !!role && REVIEW_ROLES.includes(role);
}

export const DOC_TYPE_OPTIONS = [
  { value: "policy", label: "Policy" },
  { value: "procedure", label: "Procedure" },
  { value: "evidence", label: "Evidence" },
  { value: "other", label: "Other" },
] as const;

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? "—" : d.toLocaleString([], { hour12: false });
}

export function relativeTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  const diff = Date.now() - d.getTime();
  const sec = Math.round(diff / 1000);
  if (sec < 45) return "just now";
  const min = Math.round(sec / 60);
  if (min < 60) return `${min}m ago`;
  const hr = Math.round(min / 60);
  if (hr < 24) return `${hr}h ago`;
  const day = Math.round(hr / 24);
  if (day < 14) return `${day}d ago`;
  return d.toLocaleDateString();
}

export function errorMessage(e: unknown, fallback = "Something went wrong"): string {
  return e instanceof Error && e.message ? e.message : fallback;
}

/** Documents now live inside Policies (policy/procedure) and Evidence (evidence/other). */
export const POLICY_DOC_TYPES = ["policy", "procedure"] as const;
export const EVIDENCE_DOC_TYPES = ["evidence", "other"] as const;

export function libraryHref(docType?: string | null): string {
  return docType === "evidence" || docType === "other" ? "/evidence?tab=documents" : "/policies?tab=documents";
}

export function libraryLabel(docType?: string | null): string {
  return docType === "evidence" || docType === "other" ? "evidence" : "policies";
}