# Work Order 5.2 — Chromium Computed-CSS Visual Parity Audit

**Target:** `http://127.0.0.1:3005` (live Next.js 14 production build + FastAPI `127.0.0.1:8005` + PostgreSQL `127.0.0.1:55433`)
**Design Token Baseline:** `docs/design/theme_tokens.json`
**Viewport:** `1440x900` (Headless Chromium via `scripts/visual_parity_audit.mjs`)

## Computed CSS Parity Table

| Token / Element | Token Spec (`theme_tokens.json`) | Bid Base Live Computed CSS | Status |
|---|---|---|---|
| Canvas Background (`body`) | `#FAF9F6` | `rgb(250, 249, 246)` | Match |
| Primary Ink (`body`) | `#1C1917` | `rgb(28, 25, 23)` | Match |
| Font Stack (`body`) | `Poppins, Inter, ui-sans-serif, system-ui, sans-serif` | `__Poppins_cf84ab, __Poppins_Fallback_cf84ab, __Inter_176161, ...` | Match |
| Primary Button Fill | `#1C1917` | `rgb(28, 25, 23)` | Match |
| Primary Button Radius | `2px` | `2px` | Match |
| Sidebar Background (`aside`) | `#FAFAFA` | `rgb(250, 250, 250)` | Match |
| Sidebar Width (`aside`) | `240px` | `240px` | Match |
| Card Surface (`.rounded-card`) | `#FFFFFF` | `rgb(255, 255, 255)` | Match |
| Card Border (`.rounded-card`) | `#E2E8F0` | `rgb(226, 232, 240)` | Match |
| Card Radius (`.rounded-card`) | `2px` | `2px` | Match |

## Runtime & White-Label Checks

- **Uncaught JS Page Errors:** `0` (`pageErrors: []`)
- **HTTP 5xx Responses:** `0` (`http5xx: []`)
- **Unexpected Console Errors:** `0` (`consoleErrors: []`)
- **White-Label Branding:** 100% Bid Base (`Bid Base · Procurement Intelligence`), zero third-party logos or copy.

## Captured Screenshots

- Bid Base Auth / Hero: [bidbase_auth_1440.png](screenshots/bidbase_auth_1440.png)
- Bid Base Authenticated Workbench: [bidbase_workbench_1440.png](screenshots/bidbase_workbench_1440.png)
- Bid Base Company Vault & Knowledge Graph: [bidbase_company_1440.png](screenshots/bidbase_company_1440.png)
