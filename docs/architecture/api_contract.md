# Bid Base Phase 1 REST API Contract (`/api/v1`)

## Auth & RBAC
- `POST /api/v1/auth/register` (public) -> `TokenResponse` (`access_token`, `user_id`, `workspace_id`, `role`)
- `POST /api/v1/auth/login` (public) -> `TokenResponse`
- `GET /api/v1/auth/me` (authenticated) -> `UserMeResponse`
- `GET /api/v1/auth/workspaces/{workspace_id}/members` (member) -> `WorkspaceMembershipOut[]`
- `POST /api/v1/auth/workspaces/{workspace_id}/members` (`admin`) -> `WorkspaceMembershipOut`
- `PATCH /api/v1/auth/workspaces/{workspace_id}/members/{user_id}` (`admin`) -> `WorkspaceMembershipOut`

## Stage 1: Company Onboarding, Evidence Vault & Knowledge Graph
- `PUT /api/v1/workspaces/{workspace_id}/company/profile` (`admin|capture_manager`) -> `CompanyProfileOut`
- `GET /api/v1/workspaces/{workspace_id}/company/profile` (member) -> `CompanyProfileOut`
- `GET /api/v1/workspaces/{workspace_id}/company/readiness` (member) -> `CompanyReadinessOut`
- `GET /api/v1/workspaces/{workspace_id}/company/graph` (member) -> `KnowledgeGraphOut`
- `POST /api/v1/workspaces/{workspace_id}/company/documents` (`admin|capture_manager|proposal_lead`, multipart) -> `EvidenceDocumentOut`
- `GET /api/v1/workspaces/{workspace_id}/company/documents` (member) -> `EvidenceDocumentOut[]`
- `POST|GET /api/v1/workspaces/{workspace_id}/company/certifications` -> `CertificationOut` / `CertificationOut[]`
- `POST|GET /api/v1/workspaces/{workspace_id}/company/capabilities` -> `CapabilityOut` / `CapabilityOut[]`

## Stage 2: SAM.gov Monitoring & Opportunities
- `PUT /api/v1/workspaces/{workspace_id}/sources/sam/config` (`admin|capture_manager`) -> `SourceMonitorConfigOut`
- `GET /api/v1/workspaces/{workspace_id}/sources/sam/health` (member) -> `SourceHealthOut` (`last_sync_timestamp`, quota, counts, `recent_runs`)
- `POST /api/v1/workspaces/{workspace_id}/sources/sam/sync` (`admin|capture_manager`) -> `IngestionRunOut`
- `GET /api/v1/workspaces/{workspace_id}/sources/sam/runs` (member) -> `IngestionRunOut[]`
- `GET /api/v1/workspaces/{workspace_id}/opportunities/` (member; `q`, `agency`, `naics`, `set_aside`, `status`, `active_only`) -> `OpportunityOut[]`
- `GET /api/v1/workspaces/{workspace_id}/opportunities/{opportunity_id}` (member) -> `OpportunityDetailOut`
- `GET /api/v1/workspaces/{workspace_id}/opportunities/graph/summary` (member) -> `KnowledgeGraphOut`

## Stage 3–4: Ranked Matches, Convergence Guard & Go/No-Go
- `GET /api/v1/workspaces/{workspace_id}/matches/ranked` (member; `q`, `agency`, `naics`, `set_aside`, `eligible_only`, `bookmarked_only`, `min_score`) -> `RankedOpportunityOut[]`
- `GET /api/v1/workspaces/{workspace_id}/matches/{opportunity_id}/breakdown` (member) -> `RankedOpportunityOut`
- `GET /api/v1/workspaces/{workspace_id}/pursuits/` (member) -> `PursuitOut[]`
- `POST /api/v1/workspaces/{workspace_id}/pursuits/{opportunity_id}/bookmark` (member) -> `PursuitOut`
- `POST /api/v1/workspaces/{workspace_id}/pursuits/{opportunity_id}/qualify` (`admin|capture_manager|proposal_lead`) -> `PursuitOut`
- `POST /api/v1/workspaces/{workspace_id}/pursuits/{opportunity_id}/decision` (`admin|capture_manager|approver`) -> `PursuitOut`

## Stage 5: Solution Prep & Exact Decimal Costing
- `POST /api/v1/workspaces/{workspace_id}/pursuits/{pursuit_id}/solution/decompose` (`admin|capture_manager|proposal_lead`) -> `SolutionRequirementOut[]`
- `GET /api/v1/workspaces/{workspace_id}/pursuits/{pursuit_id}/solution/requirements` (member) -> `SolutionRequirementOut[]`
- `PATCH /api/v1/workspaces/{workspace_id}/pursuits/{pursuit_id}/solution/requirements/{req_id}` (`admin|capture_manager|proposal_lead`) -> `SolutionRequirementOut`
- `PUT /api/v1/workspaces/{workspace_id}/pursuits/{pursuit_id}/solution/plan` (`admin|capture_manager|proposal_lead`) -> `SolutionPlanOut`
- `GET /api/v1/workspaces/{workspace_id}/pursuits/{pursuit_id}/solution/plan` (member) -> `SolutionPlanOut`

## Stage 6–7: Cited Proposal Studio, Human Approval Lock & Exports
- `POST /api/v1/workspaces/{workspace_id}/pursuits/{pursuit_id}/proposal/generate` (`admin|capture_manager|proposal_lead`) -> `ProposalPackageOut`
- `GET /api/v1/workspaces/{workspace_id}/pursuits/{pursuit_id}/proposal/` (member) -> `ProposalPackageOut`
- `PATCH /api/v1/workspaces/{workspace_id}/pursuits/{pursuit_id}/proposal/sections/{section_key}` (`admin|capture_manager|proposal_lead`) -> `ProposalPackageOut`
- `POST /api/v1/workspaces/{workspace_id}/pursuits/{pursuit_id}/proposal/evaluate` (member) -> `ProposalPackageOut`
- `POST /api/v1/workspaces/{workspace_id}/pursuits/{pursuit_id}/proposal/approve-lock` (`admin|approver`) -> `ProposalPackageOut` (writes SHA-256 `lock_sha256` & `ImmutableAuditRecord`)
- `GET /api/v1/workspaces/{workspace_id}/pursuits/{pursuit_id}/proposal/export/{fmt}` (`docx|pdf|xlsx`) -> binary file stream

## Stage 8: Post-Submission Tracking & Audit/PRISM Inspection
- `POST|GET /api/v1/workspaces/{workspace_id}/pursuits/{pursuit_id}/post-submission/receipt` (`receipts`) -> `SubmissionReceiptOut`
- `POST|GET /api/v1/workspaces/{workspace_id}/pursuits/{pursuit_id}/post-submission/events` -> `PostSubmissionEventOut`
- `POST|GET|PATCH /api/v1/workspaces/{workspace_id}/pursuits/{pursuit_id}/post-submission/deliverables` -> `ContractDeliverableOut`
- `GET /api/v1/workspaces/{workspace_id}/audit/` (member) -> audit records
- `GET /api/v1/workspaces/{workspace_id}/audit/verify` (member) -> `{valid, checked_count, broken_record_id}`
- `GET /api/v1/workspaces/{workspace_id}/audit/prism/facts` (member) -> PRISM facts
- `GET /api/v1/workspaces/{workspace_id}/audit/prism/assessments` (member) -> PRISM derived assessments
