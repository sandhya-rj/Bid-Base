# Bid Base Component & Visual Specification

Bid Base design token and component specification (`docs/design/theme_tokens.json`).

## 1. Brand Header & White-Label Identity
- **Mark & Wordmark:** Minimal geometric **Bid Base** emblem (`#1C1917` fill, sharp `2px` geometry) paired with `Poppins` semibold wordmark (`Bid Base`) and uppercase tracked micro-subtitle (`PROCUREMENT INTELLIGENCE`).

## 2. Compact Left Sidebar (`240px` fixed width, `#FAFAFA` background, `1px solid #E2E8F0` right border)
Navigation organized into Stage 1–8 workflow groups with `10px` uppercase tracked section labels (`tracking-[0.1em]`):
1. **INTELLIGENCE:** Overview & Ranked Feed, SAM.gov Source Health
2. **ORGANIZATION:** Company Vault & Graph
3. **CAPTURE & PREP:** Pursuits & Go/No-Go, Solution Prep & Costing
4. **SUBMISSION & AUDIT:** Proposal Studio & Compliance, Approval & Audit Trail, Post-Submission Tracking

## 3. Breadcrumb Topbar (`60px` height, `#FAF9F6/90` backdrop-blur, `1px solid #E2E8F0` bottom border)
- Left: Breadcrumb trail (`Bid Base / <Workspace> / <Active View>`).
- Right: Active Workspace selector, RBAC role pill (`Admin`, `Capture Manager`, `Proposal Lead`, `Approver`), live SAM.gov sync freshness pill (`Last Sync: <timestamp>`), and primary sharp `#1C1917` action button (`2px` radius, `10px–12px` bold uppercase).

## 4. Dotted Marketplace-Style Opportunity Cards
- Surface: `#FFFFFF` with `.bg-dot-grid` (`radial-gradient(#CBD5E1 1px, transparent 1px)`, `16px x 16px` background-size), `1px solid #E2E8F0`, `2px` border-radius, subtle hover lift.
- Header strip: Pastel accent tint (`blue`, `green`, `orange`, `purple`, `pink`) with Solicitation/Notice ID in monospace, Hybrid Match Score pill (`0–100`), and **Deterministic Eligibility Badge** (`PASS` green / `DISQUALIFIED` red — never hidden behind semantic score).
- Body: Agency, NAICS, FAR Set-Aside badge, response deadline pill, and primary/secondary action buttons (`#1C1917` solid + `#CBD5E1` outline).

## 5. Tables, Badges, Modals & Convergence Guard Banners
- **Tables:** Crisp `1px solid #E2E8F0` hairlines, `10px` uppercase `#64748B` headers, tabular numerals for currency (`Decimal` formatted) and scores.
- **Modals & Drawers:** Sharp `2px` radius, `shadow-modal`, `#FFFFFF` surface.
- **Convergence Guard Banners:**
  - `> 0.70` & no conflicts -> Green (`#F0FDF4` / `#15803D`) **VERIFIED — PROCEED**
  - `0.50 – 0.70` or conflict -> Amber (`#FFF7ED` / `#C2410C`) **CRITIQUE & RE-RETRIEVE**
  - `< 0.50` or retries exhausted -> Purple/Red (`#FAF5FF` / `#7E22CE`) **HUMAN DECISION REQUIRED**
