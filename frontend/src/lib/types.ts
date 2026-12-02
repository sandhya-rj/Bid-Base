/** TypeScript interfaces matching Bid Base FastAPI /api/v1 contracts. */

export type Role = "admin" | "capture_manager" | "proposal_lead" | "approver";

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user_id: string;
  workspace_id: string;
  role: Role;
}

export interface WorkspaceMembership {
  workspace_id: string;
  workspace_name: string;
  user_id: string;
  email: string;
  full_name: string;
  role: Role;
}

export interface UserMeResponse {
  id: string;
  email: string;
  full_name: string;
  workspaces: WorkspaceMembership[];
}

export interface CompanyProfile {
  id: string;
  workspace_id: string;
  legal_name: string;
  uei: string | null;
  cage_code: string | null;
  sam_registered: boolean;
  sam_expiry_date: string | null;
  annual_turnover_usd: string;
  naics_codes: string[];
  psc_codes: string[];
  set_aside_eligibilities: string[];
  services: string[];
  capabilities_summary: string;
  geographies: string[];
  exclusion_flags: string[];
  created_at: string;
  updated_at: string;
}

export interface CompanyProfileUpsert {
  legal_name: string;
  uei: string | null;
  cage_code: string | null;
  sam_registered: boolean;
  sam_expiry_date: string | null;
  annual_turnover_usd: string;
  naics_codes: string[];
  psc_codes: string[];
  set_aside_eligibilities: string[];
  services: string[];
  capabilities_summary: string;
  geographies: string[];
  exclusion_flags: string[];
}

export interface EvidenceDocument {
  id: string;
  company_id: string;
  workspace_id: string;
  doc_type: string;
  title: string;
  filename: string;
  content_type: string;
  storage_path: string;
  sha256_hash: string;
  extracted_text: string;
  issued_date: string | null;
  expiry_date: string | null;
  verification_status: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface Certification {
  id: string;
  company_id: string;
  evidence_document_id: string | null;
  cert_name: string;
  cert_code: string | null;
  issuer: string | null;
  issued_date: string | null;
  expiry_date: string | null;
  is_active: boolean;
  created_at: string;
}

export interface Capability {
  id: string;
  company_id: string;
  evidence_document_id: string | null;
  name: string;
  category: string;
  description: string;
  naics_codes: string[];
  past_performance_value_usd: string | null;
  created_at: string;
}

export interface ReadinessFlag {
  code: string;
  severity: "critical" | "warning";
  message: string;
  entity_type: string;
  entity_id: string;
}

export interface CompanyReadiness {
  company_id: string;
  readiness_score: number;
  status: "ready" | "action_required" | "incomplete";
  flags: ReadinessFlag[];
  document_count: number;
  certification_count: number;
  capability_count: number;
}

export interface GraphNode {
  id: string;
  graph_scope: string;
  node_type: string;
  external_key: string;
  label: string;
  properties: Record<string, unknown>;
}

export interface GraphEdge {
  id: string;
  source_node_id: string;
  target_node_id: string;
  edge_type: string;
  weight: string;
  properties: Record<string, unknown>;
}

export interface KnowledgeGraph {
  nodes: GraphNode[];
  edges: GraphEdge[];
  node_count: number;
  edge_count: number;
  connected_components: number;
}

export interface SourceMonitorConfig {
  id: string;
  workspace_id: string;
  source_name: string;
  mode: "auto" | "api_v2" | "public_search" | "bulk_csv";
  naics_filters: string[];
  keyword_filters: string[];
  set_aside_filters: string[];
  posted_days_back: number;
  daily_quota_limit: number;
  max_records_per_sync: number;
  is_enabled: boolean;
  last_sync_at: string | null;
  last_sync_status: string;
  last_error: string | null;
}

export interface IngestionRun {
  id: string;
  workspace_id: string;
  source_name: string;
  mode: string;
  status: string;
  started_at: string;
  completed_at: string | null;
  notices_seen: number;
  notices_new: number;
  notices_updated: number;
  amendments_detected: number;
  attachments_fetched: number;
  requests_spent: number;
  error_message: string | null;
  cursor_json: Record<string, unknown>;
}

export interface SourceHealth {
  source_name: string;
  status: string;
  last_sync_timestamp: string | null;
  mode: string;
  is_enabled: boolean;
  daily_quota_limit: number;
  requests_spent_today: number;
  quota_remaining: number;
  total_opportunities: number;
  active_opportunities: number;
  recent_runs: IngestionRun[];
}

export interface RuleEvaluation {
  rule_name: string;
  passed: boolean;
  severity: "hard_fail" | "warning" | "pass";
  reason: string;
  evidence_refs: string[];
}

export interface RankedOpportunity {
  opportunity_id: string;
  notice_id: string;
  solicitation_number: string | null;
  title: string;
  agency_name: string | null;
  naics_code: string | null;
  set_aside_code: string | null;
  set_aside_label: string | null;
  response_deadline: string | null;
  estimated_value_usd: string | null;
  is_vehicle_ceiling: boolean;
  ui_link: string | null;
  semantic_score_100: string;
  rrf_score: string;
  bm25_rank: number;
  dense_rank: number;
  rerank_score: string;
  reranker_model: string;
  eligible: boolean;
  overall_status: "ELIGIBLE" | "ELIGIBLE_WITH_WARNINGS" | "DISQUALIFIED";
  hard_failures: RuleEvaluation[];
  warnings: RuleEvaluation[];
  passed_rules: RuleEvaluation[];
  bookmarked: boolean;
  pursuit_stage: string;
  go_no_go_decision: string | null;
}

export interface RequirementCheck {
  req_id: string;
  text: string;
  mandatory: boolean;
  status: "VERIFIED" | "NOT_SATISFIED" | "UNKNOWN" | "HUMAN_DECISION_REQUIRED";
  gap_kind: "none" | "missing_document" | "capability_gap" | "conflict";
  confidence: string;
  evidence_fact_ids: string[];
  rationale: string;
}

export interface ConvergenceReport {
  branch: "proceed" | "critique_reretrieve" | "human_escalation";
  initial_branch: string;
  confidence_score: string;
  retries_used: number;
  max_retries: number;
  conflicts: string[];
  requirements: RequirementCheck[];
  critique_trace: Array<Record<string, unknown>>;
  recommended_action: "pursue" | "hold" | "no_bid" | "human_review";
}

export interface Pursuit {
  id: string;
  workspace_id: string;
  opportunity_id: string;
  company_id: string | null;
  stage: string;
  bookmarked: boolean;
  go_no_go_decision: string | null;
  decision_rationale: string;
  decision_at: string | null;
  semantic_score: string | null;
  rrf_score: string | null;
  eligible: boolean | null;
  eligibility_json: {
    eligible?: boolean;
    overall_status?: string;
    hard_failures?: RuleEvaluation[];
    warnings?: RuleEvaluation[];
    passed_rules?: RuleEvaluation[];
  };
  convergence_branch: string | null;
  confidence_score: string | null;
  justification_report_json: Partial<ConvergenceReport>;
  locked_audit_hash: string | null;
  created_at: string;
  updated_at: string;
}

export interface SolutionRequirement {
  id: string;
  pursuit_id: string;
  req_code: string;
  category: string;
  mandatory: boolean;
  requirement_text: string;
  source_clause_ref: string;
  mapping_strategy: "existing_capability" | "new_build" | "partner";
  mapped_capability_id: string | null;
  mapped_document_id: string | null;
  compliance_status: "COMPLIANT" | "PARTIAL" | "GAP" | "NEEDS_REVIEW";
  notes: string;
}

export interface WbsItem {
  wbs_code: string;
  title: string;
  milestone: string;
  owner: string;
  estimated_hours: string;
}

export interface SolutionPlan {
  id: string;
  pursuit_id: string;
  wbs_items_json: WbsItem[];
  staffing_json: Array<Record<string, unknown>>;
  cost_input_json: Record<string, unknown>;
  cost_breakdown_json: Record<string, unknown>;
  total_cost_usd: string;
  target_price_usd: string;
  actual_margin_pct: string;
  far_52_219_14_compliant: boolean;
  updated_at: string;
}

export interface ProposalPackage {
  id: string;
  pursuit_id: string;
  version_number: number;
  status: "draft" | "reviewed" | "approved_locked" | "submitted";
  sections_json: Record<
    string,
    {
      title: string;
      content: string;
      citations?: Array<Record<string, string>>;
    }
  >;
  compliance_matrix_json: Array<Record<string, unknown>>;
  evaluator_report_json: {
    overall_score_100?: string;
    ready_for_approval?: boolean;
    blocking_issues?: string[];
    deterministic_checks?: Array<{
      check_name: string;
      passed: boolean;
      details: string;
    }>;
    subscores?: Record<string, string>;
    citation_count?: number;
    explicit_gap_count?: number;
  };
  approved_by_user_id: string | null;
  approved_at: string | null;
  approval_checklist_json: Record<string, boolean>;
  lock_sha256: string | null;
  audit_record_id: string | null;
  updated_at: string;
}

export interface SubmissionReceipt {
  id: string;
  pursuit_id: string;
  portal_name: string;
  confirmation_number: string;
  submitted_at: string;
  bundle_sha256: string;
  notes: string;
}

export interface PostSubmissionEvent {
  id: string;
  pursuit_id: string;
  event_type: string;
  title: string;
  details: string;
  event_date: string;
  metadata_json: Record<string, unknown>;
}

export interface ContractDeliverable {
  id: string;
  pursuit_id: string;
  title: string;
  milestone_code: string;
  due_date: string | null;
  status: "planned" | "in_progress" | "delivered" | "accepted";
  deliverable_value_usd: string | null;
  fed_back_to_kg: boolean;
}

export interface AuditRecord {
  id: string;
  workspace_id: string;
  entity_type: string;
  entity_id: string;
  action: string;
  named_rule: string;
  evidence_ids: string[];
  provenance: Record<string, unknown>;
  payload: Record<string, unknown>;
  previous_hash: string;
  record_sha256: string;
  created_at: string;
}

export interface AuditVerifyResult {
  valid: boolean;
  checked_count: number;
  broken_record_id: string | null;
  reason?: string;
}

export interface PrismFact {
  id: string;
  fact_class: string;
  entity_type: string;
  entity_id: string;
  fact_key: string;
  fact_value: unknown;
  provenance_uri: string;
  source_document_id: string | null;
  content_sha256: string;
  authority_status: string;
  superseded_by_id: string | null;
  created_at: string;
}

export interface DerivedAssessment {
  id: string;
  assessment_type: string;
  target_entity_type: string;
  target_entity_id: string;
  source_fact_ids: string[];
  confidence_score: string | null;
  convergence_branch: string | null;
  requirement_status: string | null;
  named_rule: string | null;
  payload: Record<string, unknown>;
  assessment_sha256: string;
  created_by_agent: string;
  created_at: string;
}

export interface OnboardingSession {
  id: string;
  workspace_id: string;
  current_stage: number;
  completed_stages_json: number[];
  status: string;
  enrichment_pending_json: Record<string, unknown>;
  enrichment_confirmed_at: string | null;
  launched_at: string | null;
}

export interface EnrichmentResult {
  source: string;
  retrieved_at: string;
  requires_confirmation: boolean;
  fields: {
    legal_name: string;
    uei: string | null;
    uei_format_valid: boolean;
    cage_code: string | null;
    cage_format_valid: boolean;
    sam_status: string;
    sam_expiry_date: string | null;
    incorporation_state: string | null;
    naics_resolved: Array<{ code: string; label: string }>;
  };
}

export interface EnterpriseReadiness {
  workspace_id: string;
  profile_completeness_pct: number;
  legal_identity_verification: "VERIFIED" | "PARTIAL" | "UNVERIFIED";
  legal_identity_checks: {
    uei_valid: boolean;
    cage_valid: boolean;
    sam_active: boolean;
    external_confirmed: boolean;
  };
  document_verification_coverage_pct: number;
  evidence_backed_claim_coverage_pct: number;
  deterministic_compliance_readiness: "PASS" | "WARN" | "FAIL";
  compliance_rule_results: Array<{
    rule_code: string;
    rule_name: string;
    status: "PASS" | "WARN" | "FAIL";
    detail: string;
  }>;
  expiry_warnings: Array<{
    entity_type: string;
    name: string;
    expiry_date: string;
    days_remaining: number;
    severity: string;
  }>;
  unresolved_conflicts_and_ambiguities_count: number;
  open_conflicts_count: number;
  pending_entity_resolutions_count: number;
  counts: Record<string, number>;
}

export interface LegalEntity {
  id: string;
  workspace_id: string;
  company_id: string;
  entity_role: "company" | "parent_company" | "subsidiary" | "joint_venture" | "affiliate";
  legal_name: string;
  dba_names_json: string[];
  uei: string | null;
  cage_code: string | null;
  incorporation_state: string | null;
  incorporation_country: string;
  sam_status: string;
  sam_expiry_date: string | null;
  parent_entity_id: string | null;
  verification_status: string;
  source_attribution: string;
  archived_at: string | null;
}

export interface CompanyAddress {
  id: string;
  address_type: "headquarters" | "mailing" | "physical_delivery" | "branch";
  line1: string;
  line2: string | null;
  city: string;
  state: string;
  postal_code: string;
  country: string;
  is_primary: boolean;
  archived_at: string | null;
}

export interface OwnershipRecord {
  id: string;
  owner_name: string;
  owner_type: "individual" | "corporate" | "trust" | "pe_fund";
  ownership_pct: string;
  is_controlling: boolean;
  citizenship_or_jurisdiction: string | null;
  archived_at: string | null;
}

export interface CompanyClassification {
  id: string;
  classification_type: "NAICS" | "PSC" | "SET_ASIDE";
  code: string;
  label: string;
  is_primary: boolean;
  issuing_authority: string | null;
  effective_date: string | null;
  expiry_date: string | null;
  archived_at: string | null;
}

export interface FinancialRecord {
  id: string;
  fiscal_year: number;
  annual_revenue_usd: string;
  net_worth_usd: string;
  bonding_limit_usd: string;
  credit_line_usd: string;
  employee_headcount: number;
  is_audited: boolean;
  evidence_document_id: string | null;
  provenance_page: number | null;
  provenance_span: string | null;
  archived_at: string | null;
}

export interface CompanyOffering {
  id: string;
  name: string;
  offering_type: "product" | "service" | "saas" | "labor_category";
  description: string;
  naics_codes_json: string[];
  psc_codes_json: string[];
  evidence_document_id: string | null;
  archived_at: string | null;
}

export interface CompanyPersonnel {
  id: string;
  full_name: string;
  title: string;
  role_category: string;
  clearance_level: string | null;
  years_experience: number;
  credentials_json: string[];
  email: string | null;
  archived_at: string | null;
}

export interface PastPerformanceRecord {
  id: string;
  project_title: string;
  contract_number: string;
  agency_name: string;
  role: "prime" | "subcontractor" | "mentor_protege" | "joint_venture";
  contract_value_usd: string;
  period_start: string | null;
  period_end: string | null;
  cpars_rating: string | null;
  naics_code: string | null;
  scope_summary: string;
  poc_name: string | null;
  poc_email: string | null;
  evidence_document_id: string | null;
  provenance_page: number | null;
  provenance_span: string | null;
  archived_at: string | null;
}

export interface SubcontractorRecord {
  id: string;
  legal_name: string;
  uei: string | null;
  cage_code: string | null;
  capability_role: string;
  nda_signed: boolean;
  ta_signed: boolean;
  status: string;
  archived_at: string | null;
}

export interface ComplianceRuleConfig {
  id: string;
  rule_code: string;
  rule_name: string;
  category: string;
  is_enabled: boolean;
  severity: "fail" | "warn";
  config_json: Record<string, unknown>;
}

export interface CanonicalGraphNode {
  id: string;
  canonical_id: string;
  graph_scope: string;
  node_type: string;
  external_key: string;
  label: string;
  aliases: string[];
  original_mentions: string[];
  properties: Record<string, unknown>;
  document_id: string | null;
  document_version: number;
  page_number: number | null;
  text_span: string | null;
  bbox: Record<string, unknown> | null;
  source_type: string;
  confidence: string;
  verification_status: string;
  valid_from: string | null;
  valid_to: string | null;
  recorded_at: string | null;
  superseded_by_id: string | null;
}

export interface CanonicalGraphEdge {
  id: string;
  source_node_id: string;
  target_node_id: string;
  edge_type: string;
  weight: string;
  properties: Record<string, unknown>;
  document_id: string | null;
  document_version: number;
  page_number: number | null;
  text_span: string | null;
  source_type: string;
  confidence: string;
  verification_status: string;
  valid_from: string | null;
  valid_to: string | null;
  recorded_at: string | null;
  superseded_by_id: string | null;
}

export interface CanonicalGraphPayload {
  nodes: CanonicalGraphNode[];
  edges: CanonicalGraphEdge[];
  node_count: number;
  edge_count: number;
  connected_components: number;
}

export interface EntityResolutionCandidate {
  id: string;
  source_node_id: string;
  target_node_id: string;
  entity_type: string;
  match_probability: string;
  feature_weights_json: Record<string, unknown>;
  status: string;
  resolution_action: string | null;
  rationale: string | null;
  resolved_at: string | null;
}

export interface KnowledgeConflict {
  id: string;
  conflict_type: string;
  field_name: string;
  left_node_id: string | null;
  right_node_id: string | null;
  left_value: string;
  right_value: string;
  left_provenance_json: Record<string, unknown>;
  right_provenance_json: Record<string, unknown>;
  status: string;
  resolution_choice: string | null;
  rationale: string | null;
  resolved_at: string | null;
}

export interface GraphQualityMetrics {
  document_processing_coverage_pct: number;
  entity_resolution_precision_pct: number;
  duplicate_reduction_rate_pct: number;
  relationship_validation_accuracy_pct: number;
  orphaned_entities_count: number;
  missing_provenance_rate_pct: number;
  disconnected_components_count: number;
  unresolved_ambiguous_identities_count: number;
  open_conflicts_count: number;
  active_node_count: number;
  active_edge_count: number;
}

export interface GraphRagResult {
  question: string;
  summary: string;
  proof_paths: Array<{
    seed_node_id: string;
    seed_label: string;
    seed_type: string;
    hops: Array<{
      source_id: string;
      source_label: string;
      source_type: string;
      edge_type: string;
      target_id: string;
      target_label: string;
      target_type: string;
      document_id: string | null;
      page_number: number | null;
      text_span: string | null;
    }>;
  }>;
  citations: Array<{
    node_id: string;
    node_type: string;
    label: string;
    document_id: string | null;
    document_version: number;
    page_number: number | null;
    text_span: string | null;
  }>;
  neo4j_assisted: boolean;
}
