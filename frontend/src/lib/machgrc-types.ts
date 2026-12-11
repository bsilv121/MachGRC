// Types for the MachGRC document-import / mapping / assessment / deliverable API.
// They mirror backend/app/schemas/compliance.py and the dict shapes returned by the compliance services.

export type DocType = "policy" | "procedure" | "evidence" | "other";
export type DocStatus = "uploaded" | "processing" | "processed" | "needs_ocr" | "failed";
export type MappingStatus = "suggested" | "confirmed" | "rejected";
export type Confidence = "high" | "medium" | "low";
export type AssessmentStatus = "not_assessed" | "met" | "partially_met" | "not_met" | "not_applicable";
export type PoamStatus = "open" | "in_progress" | "closed" | "risk_accepted";
export type DeliverableKind = "ssp" | "poam" | "score_report";

export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface MappingCounts {
  suggested: number;
  confirmed: number;
  rejected: number;
}

export interface ProcessingLogEntry {
  ts: string;
  level: "info" | "warn" | "error" | string;
  message: string;
}

export interface DocumentItem {
  id: string;
  org_id: string;
  title: string;
  filename: string;
  content_type: string;
  file_ext: string;
  size_bytes: number;
  sha256: string;
  doc_type: DocType;
  doc_type_source: "auto" | "user";
  status: DocStatus;
  extraction_method: string | null;
  extraction_error: string | null;
  page_count: number | null;
  word_count: number | null;
  summary: string | null;
  keywords: string[];
  framework_ids: string[];
  processed_at: string | null;
  created_at: string;
  updated_at: string;
  mapping_counts: MappingCounts;
}

export interface DocumentDetail extends DocumentItem {
  processing_log: ProcessingLogEntry[];
}

export interface DocumentText {
  document_id: string;
  method: string | null;
  word_count: number | null;
  pages: { page: number | null; text: string }[];
}

export interface DocumentStats {
  total: number;
  by_status: Record<string, number>;
  by_type: Record<string, number>;
  mappings: MappingCounts;
}

export interface Excerpt {
  page: number | null;
  text: string;
  score?: number;
}

export interface DocumentMapping {
  id: string;
  document_id: string;
  document_title: string;
  document_type: DocType;
  framework_id: string;
  framework_name: string;
  requirement_id: string;
  requirement_code: string;
  requirement_title: string;
  control_id: string | null;
  control_title: string | null;
  score: number; // 0..1
  confidence: Confidence;
  method: "lexical" | "citation" | "llm" | "manual" | string;
  rationale: string | null;
  excerpts: Excerpt[];
  status: MappingStatus;
  evidence_id: string | null;
  reviewed_at: string | null;
  created_at: string;
}

export interface FrameworkCatalogItem {
  id: string;
  name: string;
  version: string;
  category: string | null;
  description: string | null;
  requirement_count: number;
  selected: boolean;
  selected_at: string | null;
  assessed_count: number;
  requirements_with_evidence: number;
}

export interface FrameworkSelectionResult {
  framework_id: string;
  selected: boolean;
  controls_created: number;
}

export interface LinkedDocument {
  mapping_id: string;
  document_id: string;
  title: string;
  doc_type: DocType;
  filename: string;
  score: number;
  confidence: Confidence;
  status: MappingStatus;
  excerpt: string | null;
  page: number | null;
}

export interface AssessmentRequirement {
  requirement_id: string;
  code: string;
  title: string;
  description: string | null;
  domain_code: string;
  domain_name: string;
  point_value: number | null;
  meta: Record<string, unknown>;
  status: AssessmentStatus; // stored (reviewer) status
  effective_status: AssessmentStatus; // what the score uses
  status_source: "assessed" | "suggested" | "unassessed";
  suggested_status: AssessmentStatus | null;
  implementation_statement: string | null;
  responsible_role: string | null;
  notes: string | null;
  assessed_at: string | null;
  confirmed_documents: LinkedDocument[];
  suggested_documents: LinkedDocument[];
  controls: { id: string; title: string; status: string }[];
  evidence_count: number;
}

export interface AssessmentDomain {
  code: string;
  name: string;
  requirements: AssessmentRequirement[];
}

export interface SprsDeduction {
  code: string;
  title: string;
  status: AssessmentStatus;
  point_value: number | null;
  deduction: number;
}

export interface Sprs {
  score: number;
  max_score: number;
  min_score: number;
  scoreable: boolean;
  ssp_in_place: boolean;
  deductions: SprsDeduction[];
  total_deducted: number;
  level2_tier: "final" | "conditional" | "not_eligible";
  level2_status: string;
  poam_allowed: boolean;
  poam_blockers: { code: string; title: string; status: string; point_value: number | null; reason: string }[];
  conditional_min_score: number;
  note: string | null;
}

export interface Level1Result {
  practices_total: number;
  practices_met: number;
  all_met: boolean;
  status: string;
  unmet: { code: string; title: string; status: string }[];
}

export interface DomainScore {
  code: string;
  name: string;
  total: number;
  met: number;
  partially_met: number;
  not_met: number;
  not_applicable: number;
  not_assessed: number;
  score_pct: number;
}

export interface ScoreGap {
  requirement_id: string;
  code: string;
  title: string;
  domain: string;
  status: AssessmentStatus;
  point_value: number | null;
  deduction: number | null;
  evidence_count: number;
}

export interface FrameworkScore {
  framework: { id: string; name: string; version: string; category: string | null };
  generated_at: string;
  method: "sprs" | "pass_fail" | "weighted";
  include_suggestions: boolean;
  total_requirements: number;
  applicable_requirements: number;
  counts: Record<AssessmentStatus, number>;
  assessed_count: number;
  assessed_pct: number;
  human_assessed_count: number;
  suggested_count: number;
  score_pct: number;
  rating: "Strong" | "Moderate" | "At risk" | "Critical gap";
  domain_scores: DomainScore[];
  gaps: ScoreGap[];
  caveats: string[];
  sprs?: Sprs;
  level1?: Level1Result;
}

export interface AssessmentResponse {
  framework: { id: string; name: string; version: string; category: string | null };
  score: FrameworkScore;
  domains: AssessmentDomain[];
}

export interface AssessmentUpdate {
  status?: AssessmentStatus;
  implementation_statement?: string;
  responsible_role?: string;
  notes?: string;
}

export interface OverviewFramework {
  id: string;
  name: string;
  version: string;
  method: "sprs" | "pass_fail" | "weighted";
  score_pct: number;
  rating: string;
  counts: Record<AssessmentStatus, number>;
  total_requirements: number;
  assessed_pct: number;
  requirements_with_evidence: number;
  sprs: number | null;
  level2_status: string | null;
  level1_met: boolean | null;
}

export interface ComplianceOverview {
  frameworks: OverviewFramework[];
  available_frameworks: number;
  documents: DocumentStats;
}

export interface Milestone {
  description: string;
  due_date: string | null;
  done: boolean;
}

export interface PoamItem {
  id: string;
  item_number: number;
  requirement_id: string;
  requirement_code: string | null;
  requirement_title: string | null;
  domain: string | null;
  requirement_status: AssessmentStatus | null;
  weakness: string | null;
  point_value: number | null;
  responsible_party: string | null;
  resources_required: string | null;
  scheduled_completion: string | null;
  milestones: Milestone[];
  status: PoamStatus;
  comments: string | null;
  identified_by: string | null;
  poam_eligible: boolean | null; // CMMC L2 only; null elsewhere
}

export interface PoamUpdate {
  weakness?: string;
  responsible_party?: string;
  resources_required?: string;
  scheduled_completion?: string | null;
  milestones?: Milestone[];
  status?: PoamStatus;
  comments?: string;
}

export interface SystemProfile {
  system_name?: string | null;
  system_abbreviation?: string | null;
  system_description?: string | null;
  operating_status?: string | null;
  data_types?: string | null;
  categorization?: string | null;
  system_owner?: string | null;
  security_officer?: string | null;
  authorizing_official?: string | null;
  boundary_description?: string | null;
  environment_description?: string | null;
  network_architecture?: string | null;
  interconnections?: { name?: string; type?: string; description?: string }[] | null;
  roles?: { role?: string; name?: string; responsibilities?: string }[] | null;
  cage_code?: string | null;
  duns_uei?: string | null;
}

export interface DeliverableKindInfo {
  kind: DeliverableKind;
  label: string;
  formats: string[];
}

export interface Deliverable {
  id: string;
  org_id: string;
  title: string;
  report_type: DeliverableKind;
  format: string;
  status: string;
  parameters: {
    framework_id?: string;
    framework_name?: string;
    filename?: string;
    size_bytes?: number;
    include_suggestions?: boolean;
    headline?: string;
    score_pct?: number;
    sprs?: number | null;
  } | null;
  generated_at: string | null;
  file_url: string | null;
  created_at: string;
}

export interface DeliverableCreate {
  kind: DeliverableKind;
  framework_id: string;
  format: string;
  include_suggestions?: boolean;
  include_unassessed?: boolean;
}
