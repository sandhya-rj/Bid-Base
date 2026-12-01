import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";

const require = createRequire(path.resolve("frontend/package.json"));
const { chromium } = require("@playwright/test");

const FRONTEND_URL = "http://127.0.0.1:3005";
const BACKEND_URL = "http://127.0.0.1:8005";
const SCREENSHOT_PATH = path.resolve("docs/design/screenshots/bidbase_e2e_audit_1440.png");

function resolveChromiumExecutable() {
  const defaultPath = chromium.executablePath();
  if (defaultPath && fs.existsSync(defaultPath)) return defaultPath;
  const cacheRoot = path.join(process.env.LOCALAPPDATA || "", "ms-playwright");
  if (fs.existsSync(cacheRoot)) {
    const dirs = fs
      .readdirSync(cacheRoot)
      .filter((d) => d.startsWith("chromium_headless_shell-"))
      .sort()
      .reverse();
    for (const d of dirs) {
      const candidate = path.join(
        cacheRoot,
        d,
        "chrome-headless-shell-win64",
        "chrome-headless-shell.exe"
      );
      if (fs.existsSync(candidate)) return candidate;
    }
  }
  return undefined;
}

function assert(cond, msg) {
  if (!cond) {
    throw new Error(`E2E Assertion Failed: ${msg}`);
  }
}

async function main() {
  fs.mkdirSync(path.dirname(SCREENSHOT_PATH), { recursive: true });
  const browser = await chromium.launch({
    headless: true,
    executablePath: resolveChromiumExecutable(),
  });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();

  const pageErrors = [];
  const http5xx = [];
  page.on("pageerror", (err) => pageErrors.push(String(err)));
  page.on("response", (res) => {
    if (res.status() >= 500) {
      http5xx.push(`${res.status()} ${res.url()}`);
    }
  });

  const ts = Date.now();
  console.log("[E2E] 0. Registering fresh workspace & user...");
  await page.goto(FRONTEND_URL, { waitUntil: "networkidle" });
  await page.click('[data-testid="auth-register-tab"]');
  await page.fill('[data-testid="auth-fullname"]', "E2E Capture Officer");
  await page.fill('[data-testid="auth-workspace"]', `Acme Federal E2E ${ts}`);
  await page.fill('[data-testid="auth-email"]', `e2e_${ts}@example.com`);
  await page.fill('[data-testid="auth-password"]', "BidBaseE2E2026!");
  await page.click('[data-testid="auth-submit"]');
  await page.waitForSelector("aside", { timeout: 15000 });

  // Stage 1: Company Profile & Knowledge Graph
  console.log("[E2E] 1. Stage 1 — Company Onboarding & Knowledge Graph...");
  await page.click('[data-testid="nav-company"]');
  await page.waitForSelector('[data-testid="company-legal-name"]', { timeout: 10000 });
  await page.fill('[data-testid="company-legal-name"]', "Acme Federal Cloud LLC");
  await page.fill('[data-testid="company-uei"]', "ACME12345678");
  await page.fill(
    '[data-testid="company-summary"]',
    "Cloud Zero Trust migration, FedRAMP High DevSecOps, ISO 27001, cybersecurity modernization"
  );
  await page.click('button:has-text("Save Profile & Sync Graph")');
  await page.waitForSelector("text=Readiness Score", { timeout: 10000 });
  await page.waitForSelector("text=/100", { timeout: 10000 });

  // Stage 2: Live SAM.gov Monitoring & Sync
  console.log("[E2E] 2. Stage 2 — Live SAM.gov Ingestion & Health...");
  await page.click('[data-testid="nav-sources"]');
  await page.waitForSelector('[data-testid="sam-sync-btn"]', { timeout: 10000 });
  await page.click('[data-testid="sam-sync-btn"]');
  // Wait for sync to finish (button re-enables with "Sync SAM.gov Now")
  await page.waitForFunction(
    () => {
      const btn = document.querySelector('[data-testid="sam-sync-btn"]');
      return btn && !btn.hasAttribute("disabled") && btn.textContent?.includes("Sync SAM.gov Now");
    },
    null,
    { timeout: 60000 }
  );

  // Stage 3: Hybrid Ranked Feed
  console.log("[E2E] 3. Stage 3 — Hybrid Ranked Feed (BM25 + Dense + RRF + Reranker)...");
  await page.click('[data-testid="nav-feed"]');
  await page.waitForSelector('button:has-text("Inspect & Qualify")', { timeout: 20000 });
  const bookmarkBtn = page.locator('button[aria-label="Bookmark opportunity"]').first();
  await bookmarkBtn.click();
  await page.locator('button:has-text("Inspect & Qualify")').first().click();

  // Stage 4: Convergence Guard Qualification & Go/No-Go Decision
  console.log("[E2E] 4. Stage 4 — Convergence Guard & Go/No-Go Gate...");
  await page.waitForSelector('[data-testid="qualify-btn"]', { timeout: 10000 });
  await page.click('[data-testid="qualify-btn"]');
  await page.waitForSelector('[data-testid="decision-pursue-btn"]', { timeout: 15000 });
  await page.click('[data-testid="decision-pursue-btn"]');

  // Stage 5: Solution Prep & Exact Decimal Costing
  console.log("[E2E] 5. Stage 5 — Solution Prep Decomposition & Decimal Costing...");
  await page.waitForSelector('[data-testid="decompose-btn"]', { timeout: 15000 });
  await page.click('[data-testid="decompose-btn"]');
  await page.waitForSelector("table tbody tr", { timeout: 15000 });
  await page.click('[data-testid="save-plan-btn"]');
  await page.waitForSelector("text=FAR 52.219-14", { timeout: 15000 });
  await page.click('button:has-text("Proceed to Proposal Studio")');

  // Stage 6-7: Cited Proposal Studio, Approve & Lock SHA-256, and Binary Exports
  console.log("[E2E] 6-7. Stage 6-7 — Cited Proposal Studio, SHA-256 Lock & Exports...");
  await page.waitForSelector('[data-testid="generate-proposal-btn"]', { timeout: 15000 });
  await page.click('[data-testid="generate-proposal-btn"]');
  await page.waitForSelector('[data-testid="approve-lock-btn"]', { timeout: 15000 });
  await page.click('[data-testid="approve-lock-btn"]');
  await page.waitForSelector("text=LOCKED · SHA-256", { timeout: 15000 });

  // Verify real binary DOCX / PDF / XLSX downloads via authenticated API call
  const exportCheck = await page.evaluate(async (backendUrl) => {
    const token = window.localStorage.getItem("bidbase_token");
    const meRes = await fetch(`${backendUrl}/api/v1/auth/me`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    const me = await meRes.json();
    const wsId = me.workspaces[0].workspace_id;
    const pRes = await fetch(`${backendUrl}/api/v1/workspaces/${wsId}/pursuits/`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    const pursuits = await pRes.json();
    const pursuitId = pursuits[0].id;

    const results = {};
    for (const fmt of ["docx", "pdf", "xlsx"]) {
      const res = await fetch(
        `${backendUrl}/api/v1/workspaces/${wsId}/pursuits/${pursuitId}/proposal/export/${fmt}`,
        { headers: { Authorization: `Bearer ${token}` } }
      );
      const buf = new Uint8Array(await res.arrayBuffer());
      results[fmt] = {
        status: res.status,
        size: buf.length,
        head: String.fromCharCode(...buf.slice(0, 4)),
      };
    }
    return results;
  }, BACKEND_URL);

  assert(exportCheck.docx.status === 200 && exportCheck.docx.head.startsWith("PK"), "DOCX export invalid");
  assert(exportCheck.pdf.status === 200 && exportCheck.pdf.head.startsWith("%PDF"), "PDF export invalid");
  assert(exportCheck.xlsx.status === 200 && exportCheck.xlsx.head.startsWith("PK"), "XLSX export invalid");
  console.log("[E2E] Export magic-bytes verified:", JSON.stringify(exportCheck));

  await page.click('button:has-text("Post-Submission Tracking")');

  // Stage 8: Post-Submission Receipt, Deliverables KG Feedback & Audit Chain Verification
  console.log("[E2E] 8. Stage 8 — Manual Receipt, Deliverables KG Feedback & Audit Chain...");
  await page.waitForSelector('[data-testid="log-receipt-btn"]', { timeout: 15000 });
  await page.fill('input[placeholder*="Confirmation"]', `SAM-E2E-${ts}`);
  await page.click('[data-testid="log-receipt-btn"]');
  await page.waitForSelector(`text=SAM-E2E-${ts}`, { timeout: 10000 });

  await page.fill('input[placeholder*="Deliverable title"]', "Zero-Trust ATO Package");
  await page.click('button:has-text("Add Deliverable")');
  await page.waitForSelector("text=Zero-Trust ATO Package", { timeout: 10000 });
  await page.locator("table tbody tr select").first().selectOption("accepted");
  await page.waitForSelector("text=FED TO KG", { timeout: 10000 });

  await page.click('[data-testid="nav-audit"]');
  await page.waitForSelector('button:has-text("Verify SHA-256 Audit Chain")', { timeout: 10000 });
  await page.click('button:has-text("Verify SHA-256 Audit Chain")');
  await page.waitForSelector("text=CHAIN VALID", { timeout: 10000 });

  await page.screenshot({ path: SCREENSHOT_PATH, fullPage: false });

  await browser.close();

  assert(pageErrors.length === 0, `Uncaught page errors: ${pageErrors.join("; ")}`);
  assert(http5xx.length === 0, `HTTP 5xx errors: ${http5xx.join("; ")}`);

  console.log("[E2E] ALL 8 STAGES PASSED WITH ZERO PAGE ERRORS AND ZERO 5XX!");
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
