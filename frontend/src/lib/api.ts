/** Typed REST API client for Bid Base FastAPI backend. */

import type {
  AuditRecord,
  AuditVerifyResult,
  Capability,
  Certification,
  CompanyProfile,
  CompanyProfileUpsert,
  CompanyReadiness,
  ContractDeliverable,
  DerivedAssessment,
  EvidenceDocument,
  IngestionRun,
  KnowledgeGraph,
  PostSubmissionEvent,
  PrismFact,
  ProposalPackage,
  Pursuit,
  RankedOpportunity,
  Role,
  SolutionPlan,
  SolutionRequirement,
  SourceHealth,
  SourceMonitorConfig,
  SubmissionReceipt,
  TokenResponse,
  UserMeResponse,
  WorkspaceMembership,
} from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("bidbase_token");
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  tokenOverride?: string | null
): Promise<T> {
  const token = tokenOverride !== undefined ? tokenOverride : getStoredToken();
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (
    options.body &&
    !(options.body instanceof FormData) &&
    !headers.has("Content-Type")
  ) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}/api/v1${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) {
        detail =
          typeof errBody.detail === "string"
            ? errBody.detail
            : JSON.stringify(errBody.detail);
      }
    } catch {
      // ignore non-json error bodies
    }
    throw new ApiError(res.status, detail);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

// Auth & RBAC
export const apiAuth = {
  register: (body: {
    email: string;
    password: string;
    full_name: string;
    workspace_name: string;
  }) =>
    apiFetch<TokenResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  login: (body: { email: string; password: string }) =>
    apiFetch<TokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  me: (token?: string) => apiFetch<UserMeResponse>("/auth/me", {}, token),
  listMembers: (wsId: string) =>
    apiFetch<WorkspaceMembership[]>(`/auth/workspaces/${wsId}/members`),
  addMember: (
    wsId: string,
    body: { email: string; full_name: string; password: string; role: Role }
  ) =>
    apiFetch<WorkspaceMembership>(`/auth/workspaces/${wsId}/members`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
};

// Stage 1: Company & Vault
export const apiCompany = {
  getProfile: (wsId: string) =>
    apiFetch<CompanyProfile>(`/workspaces/${wsId}/company/profile`),
  upsertProfile: (wsId: string, body: CompanyProfileUpsert) =>
    apiFetch<CompanyProfile>(`/workspaces/${wsId}/company/profile`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  getReadiness: (wsId: string) =>
    apiFetch<CompanyReadiness>(`/workspaces/${wsId}/company/readiness`),
  getGraph: (wsId: string) =>
    apiFetch<KnowledgeGraph>(`/workspaces/${wsId}/company/graph`),
  listDocuments: (wsId: string) =>
    apiFetch<EvidenceDocument[]>(`/workspaces/${wsId}/company/documents`),
  uploadDocument: (wsId: string, formData: FormData) =>
    apiFetch<EvidenceDocument>(`/workspaces/${wsId}/company/documents`, {
      method: "POST",
      body: formData,
    }),
  listCertifications: (wsId: string) =>
    apiFetch<Certification[]>(`/workspaces/${wsId}/company/certifications`),
  createCertification: (
    wsId: string,
    body: {
      cert_name: string;
      cert_code?: string | null;
      issuer?: string | null;
      expiry_date?: string | null;
      evidence_document_id?: string | null;
    }
  ) =>
    apiFetch<Certification>(`/workspaces/${wsId}/company/certifications`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  listCapabilities: (wsId: string) =>
    apiFetch<Capability[]>(`/workspaces/${wsId}/company/capabilities`),
  createCapability: (
    wsId: string,
    body: {
      name: string;
      category: string;
      description: string;
      naics_codes: string[];
      past_performance_value_usd?: string | null;
      evidence_document_id?: string | null;
    }
  ) =>
    apiFetch<Capability>(`/workspaces/${wsId}/company/capabilities`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
};

// Stage 2: SAM.gov Monitoring & Opportunities
export const apiSources = {
  getHealth: (wsId: string) =>
    apiFetch<SourceHealth>(`/workspaces/${wsId}/sources/sam/health`),
  upsertConfig: (
    wsId: string,
    body: {
      mode: string;
      naics_filters: string[];
      keyword_filters: string[];
      set_aside_filters: string[];
      posted_days_back: number;
      daily_quota_limit: number;
      max_records_per_sync: number;
      is_enabled: boolean;
    }
  ) =>
    apiFetch<SourceMonitorConfig>(`/workspaces/${wsId}/sources/sam/config`, {
      method: "PUT",
      body: JSON.stringify(body),
    }),
  triggerSync: (
    wsId: string,
    body: { mode?: string | null; max_records?: number | null; fetch_attachments?: boolean }
  ) =>
    apiFetch<IngestionRun>(`/workspaces/${wsId}/sources/sam/sync`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  getOpportunityGraph: (wsId: string) =>
    apiFetch<KnowledgeGraph>(`/workspaces/${wsId}/opportunities/graph/summary`),
};

// Stage 3-4: Ranked Matches & Pursuits
export const apiMatches = {
  ranked: (
    wsId: string,
    params: {
      q?: string;
      agency?: string;
      naics?: string;
      set_aside?: string;
      eligible_only?: boolean;
      bookmarked_only?: boolean;
    } = {}
  ) => {
    const sp = new URLSearchParams();
    if (params.q) sp.set("q", params.q);
    if (params.agency) sp.set("agency", params.agency);
    if (params.naics) sp.set("naics", params.naics);
    if (params.set_aside) sp.set("set_aside", params.set_aside);
    if (params.eligible_only) sp.set("eligible_only", "true");
    if (params.bookmarked_only) sp.set("bookmarked_only", "true");
    const qs = sp.toString();
    return apiFetch<RankedOpportunity[]>(
      `/workspaces/${wsId}/matches/ranked${qs ? `?${qs}` : ""}`
    );
  },
  listPursuits: (wsId: string) =>
    apiFetch<Pursuit[]>(`/workspaces/${wsId}/pursuits/`),
  toggleBookmark: (wsId: string, oppId: string, bookmarked: boolean) =>
    apiFetch<Pursuit>(`/workspaces/${wsId}/pursuits/${oppId}/bookmark`, {
      method: "POST",
      body: JSON.stringify({ bookmarked }),
    }),
  qualify: (wsId: string, oppId: string) =>
    apiFetch<Pursuit>(`/workspaces/${wsId}/pursuits/${oppId}/qualify`, {
      method: "POST",
    }),
  decision: (
    wsId: string,
    oppId: string,
    decision: "pursue" | "hold" | "no_bid",
    rationale: string
  ) =>
    apiFetch<Pursuit>(`/workspaces/${wsId}/pursuits/${oppId}/decision`, {
      method: "POST",
      body: JSON.stringify({ decision, rationale }),
    }),
};

// Stage 5: Solution Prep
export const apiSolution = {
  decompose: (wsId: string, pursuitId: string) =>
    apiFetch<SolutionRequirement[]>(
      `/workspaces/${wsId}/pursuits/${pursuitId}/solution/decompose`,
      { method: "POST" }
    ),
  listRequirements: (wsId: string, pursuitId: string) =>
    apiFetch<SolutionRequirement[]>(
      `/workspaces/${wsId}/pursuits/${pursuitId}/solution/requirements`
    ),
  updateRequirement: (
    wsId: string,
    pursuitId: string,
    reqId: string,
    body: Partial<{
      mapping_strategy: string;
      compliance_status: string;
      notes: string;
    }>
  ) =>
    apiFetch<SolutionRequirement>(
      `/workspaces/${wsId}/pursuits/${pursuitId}/solution/requirements/${reqId}`,
      { method: "PATCH", body: JSON.stringify(body) }
    ),
  getPlan: (wsId: string, pursuitId: string) =>
    apiFetch<SolutionPlan>(
      `/workspaces/${wsId}/pursuits/${pursuitId}/solution/plan`
    ),
  upsertPlan: (wsId: string, pursuitId: string, body: Record<string, unknown>) =>
    apiFetch<SolutionPlan>(
      `/workspaces/${wsId}/pursuits/${pursuitId}/solution/plan`,
      { method: "PUT", body: JSON.stringify(body) }
    ),
};

// Stage 6-7: Proposals & Export
export const apiProposals = {
  generate: (wsId: string, pursuitId: string) =>
    apiFetch<ProposalPackage>(
      `/workspaces/${wsId}/pursuits/${pursuitId}/proposal/generate`,
      { method: "POST" }
    ),
  get: (wsId: string, pursuitId: string) =>
    apiFetch<ProposalPackage>(
      `/workspaces/${wsId}/pursuits/${pursuitId}/proposal/`
    ),
  editSection: (
    wsId: string,
    pursuitId: string,
    sectionKey: string,
    content: string
  ) =>
    apiFetch<ProposalPackage>(
      `/workspaces/${wsId}/pursuits/${pursuitId}/proposal/sections/${sectionKey}`,
      { method: "PATCH", body: JSON.stringify({ content }) }
    ),
  approveLock: (
    wsId: string,
    pursuitId: string,
    checklist: Record<string, boolean>,
    approval_notes: string
  ) =>
    apiFetch<ProposalPackage>(
      `/workspaces/${wsId}/pursuits/${pursuitId}/proposal/approve-lock`,
      {
        method: "POST",
        body: JSON.stringify({ checklist, approval_notes }),
      }
    ),
  downloadExport: async (
    wsId: string,
    pursuitId: string,
    fmt: "docx" | "pdf" | "xlsx"
  ): Promise<Blob> => {
    const token = getStoredToken();
    const res = await fetch(
      `${API_BASE}/api/v1/workspaces/${wsId}/pursuits/${pursuitId}/proposal/export/${fmt}`,
      {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      }
    );
    if (!res.ok) {
      throw new ApiError(res.status, `Export failed (${res.status})`);
    }
    return await res.blob();
  },
};

// Stage 8: Post-Submission & Audit/PRISM
export const apiPostSubmission = {
  logReceipt: (
    wsId: string,
    pursuitId: string,
    body: { portal_name: string; confirmation_number: string; notes: string }
  ) =>
    apiFetch<SubmissionReceipt>(
      `/workspaces/${wsId}/pursuits/${pursuitId}/post-submission/receipt`,
      { method: "POST", body: JSON.stringify(body) }
    ),
  listReceipts: (wsId: string, pursuitId: string) =>
    apiFetch<SubmissionReceipt[]>(
      `/workspaces/${wsId}/pursuits/${pursuitId}/post-submission/receipts`
    ),
  createEvent: (
    wsId: string,
    pursuitId: string,
    body: { event_type: string; title: string; details: string }
  ) =>
    apiFetch<PostSubmissionEvent>(
      `/workspaces/${wsId}/pursuits/${pursuitId}/post-submission/events`,
      { method: "POST", body: JSON.stringify(body) }
    ),
  listEvents: (wsId: string, pursuitId: string) =>
    apiFetch<PostSubmissionEvent[]>(
      `/workspaces/${wsId}/pursuits/${pursuitId}/post-submission/events`
    ),
  createDeliverable: (
    wsId: string,
    pursuitId: string,
    body: {
      title: string;
      milestone_code: string;
      deliverable_value_usd?: string | null;
    }
  ) =>
    apiFetch<ContractDeliverable>(
      `/workspaces/${wsId}/pursuits/${pursuitId}/post-submission/deliverables`,
      { method: "POST", body: JSON.stringify(body) }
    ),
  listDeliverables: (wsId: string, pursuitId: string) =>
    apiFetch<ContractDeliverable[]>(
      `/workspaces/${wsId}/pursuits/${pursuitId}/post-submission/deliverables`
    ),
  updateDeliverable: (
    wsId: string,
    pursuitId: string,
    delivId: string,
    status: string
  ) =>
    apiFetch<ContractDeliverable>(
      `/workspaces/${wsId}/pursuits/${pursuitId}/post-submission/deliverables/${delivId}`,
      { method: "PATCH", body: JSON.stringify({ status }) }
    ),
};

export const apiAudit = {
  list: (wsId: string) =>
    apiFetch<AuditRecord[]>(`/workspaces/${wsId}/audit/`),
  verify: (wsId: string) =>
    apiFetch<AuditVerifyResult>(`/workspaces/${wsId}/audit/verify`),
  prismFacts: (wsId: string) =>
    apiFetch<PrismFact[]>(`/workspaces/${wsId}/audit/prism/facts`),
  prismAssessments: (wsId: string) =>
    apiFetch<DerivedAssessment[]>(`/workspaces/${wsId}/audit/prism/assessments`),
};
