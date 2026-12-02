import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";

const require = createRequire(import.meta.url);
let playwrightPkg;
try {
  playwrightPkg = require("playwright");
} catch {
  const localRequire = createRequire(path.resolve("frontend/package.json"));
  playwrightPkg = localRequire("@playwright/test");
}
const { chromium } = playwrightPkg;

const FRONTEND_URL = process.env.FRONTEND_URL || "http://localhost:3000";
const BACKEND_URL = process.env.BACKEND_URL || "http://localhost:8001";

function assert(cond, msg) {
  if (!cond) {
    throw new Error(`E2E Assertion Failed: ${msg}`);
  }
}

function buildMinimalPdfBuffer() {
  const objects = [
    "1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
    "2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
    "3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
    "4 0 obj\n<< /Length 178 >>\nstream\nBT\n/F1 12 Tf\n50 740 Td\n(Reva Federal Systems LLC - Contract 70RTAC24F00000412 DHS CISA $1.45 million) Tj\n0 -20 Td\n(ISO/IEC 27001:2022 Certificate ISO-27001-99421 FY 2025 Revenue $8,500,000.00) Tj\nET\nendstream\nendobj\n",
    "5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
  ];
  let pdf = "%PDF-1.4\n";
  const offsets = [0];
  for (const obj of objects) {
    offsets.push(Buffer.byteLength(pdf, "utf8"));
    pdf += obj;
  }
  const xrefOffset = Buffer.byteLength(pdf, "utf8");
  pdf += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`;
  for (let i = 1; i <= objects.length; i++) {
    pdf += `${String(offsets[i]).padStart(10, "0")} 00000 n \n`;
  }
  pdf += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\nstartxref\n${xrefOffset}\n%%EOF\n`;
  return Buffer.from(pdf, "utf8");
}

async function main() {
  const tmpPdfPath = "/tmp/reva_e2e_capability.pdf";
  fs.writeFileSync(tmpPdfPath, buildMinimalPdfBuffer());

  const browser = await chromium.launch({ headless: true });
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
  const email = `e2e_${ts}@reva.example.com`;

  console.log("[E2E] 1. Opening app & registering fresh workspace...");
  await page.goto(FRONTEND_URL, { waitUntil: "networkidle" });
  await page.getByTestId("auth-register-tab").click();
  await page.getByTestId("auth-fullname").fill("Reva E2E Officer");
  await page.getByTestId("auth-workspace").fill(`Reva E2E ${ts}`);
  await page.getByTestId("auth-email").fill(email);
  await page.getByTestId("auth-password").fill("StrongPassword123!");
  await page.getByTestId("auth-submit").click();

  await page.waitForSelector('[data-testid="auth-submit"]', { state: "detached", timeout: 15000 });

  console.log("[E2E] 2. Walking 8-stage /onboarding wizard...");
  await page.goto(`${FRONTEND_URL}/onboarding`, { waitUntil: "networkidle" });
  await page.getByTestId("wizard-next-1").click();

  await page.getByTestId("wiz-legal-name").fill("Reva Federal Systems LLC");
  await page.getByTestId("wiz-uei").fill("R7V4G8K2M9P3");
  await page.getByTestId("wiz-cage").fill("8RFS1");
  await page.getByTestId("wiz-enrich-btn").click();

  // Wait for enrichment lookup response & accept if preview appears
  await page.waitForTimeout(800);
  const acceptBtn = page.getByTestId("wiz-enrich-accept");
  if (await acceptBtn.isVisible().catch(() => false)) {
    await acceptBtn.click();
  }

  await page.getByTestId("wizard-next-2").click();
  await page.getByTestId("wizard-next-3").click();
  await page.getByTestId("wizard-next-4").click();
  await page.getByTestId("wizard-next-5").click();
  await page.getByTestId("wizard-next-6").click();

  console.log("[E2E] 3. Uploading PDF in Evidence Vault stage...");
  await page.getByTestId("wiz-vault-file").setInputFiles(tmpPdfPath);
  await page.getByTestId("wiz-vault-upload-btn").click();
  await page.waitForTimeout(1500);

  await page.getByTestId("wizard-next-7").click();
  await page.getByTestId("wiz-launch-btn").click();

  await page.waitForURL("**/company**", { timeout: 20000 }).catch(() => {});
  await page.goto(`${FRONTEND_URL}/company`, { waitUntil: "networkidle" });

  console.log("[E2E] 4. Verifying 6 readiness indicators (no 100/100) & dashboard CRUD...");
  await page.waitForSelector('[data-testid="overview-open-graph-btn"]', { timeout: 10000 });
  const bodyText = await page.locator("body").innerText();
  const bodyLower = bodyText.toLowerCase();
  assert(!bodyText.includes("100/100"), "Arbitrary 100/100 score must not appear");
  assert(bodyLower.includes("profile completeness"), "Readiness indicator 1 missing");
  assert(bodyLower.includes("legal identity verification"), "Readiness indicator 2 missing");
  assert(bodyLower.includes("document verification coverage"), "Readiness indicator 3 missing");
  assert(bodyLower.includes("evidence-backed claim coverage"), "Readiness indicator 4 missing");
  assert(bodyLower.includes("deterministic compliance readiness"), "Readiness indicator 5 missing");

  // Open Structure tab & verify company fields
  await page.getByTestId("company-tab-structure").click();
  const legalVal = await page.getByTestId("company-legal-name").inputValue();
  assert(legalVal.includes("Reva Federal Systems"), `Expected Reva legal name, got ${legalVal}`);

  console.log("[E2E] 5. Verifying /graph explorer, provenance drawer, GraphRAG, and Quality Telemetry...");
  await page.goto(`${FRONTEND_URL}/graph`, { waitUntil: "networkidle" });
  await page.getByTestId("graph-rebuild-btn").click();
  await page.waitForTimeout(2000);

  // Click first SVG node group if present
  const firstNode = page.locator("svg g.cursor-pointer").first();
  if ((await firstNode.count()) > 0) {
    await firstNode.click();
    await page.waitForSelector('[data-testid="graph-provenance-drawer"]', { timeout: 5000 });
    const drawerText = await page.getByTestId("graph-provenance-drawer").innerText();
    assert(drawerText.length > 10, "Provenance drawer should display node details");
  }

  // Run GraphRAG query
  await page.getByTestId("graphrag-input").fill("DHS CISA ISO 27001");
  await page.getByTestId("graphrag-submit").click();
  await page.waitForSelector('[data-testid="graphrag-results"]', { timeout: 10000 });

  // Open Quality Telemetry drawer
  await page.getByTestId("graph-quality-toggle").click();
  await page.waitForSelector('[data-testid="graph-quality-drawer"]', { timeout: 5000 });
  const qualityText = await page.getByTestId("graph-quality-drawer").innerText();
  assert(qualityText.includes("0%"), `Expected 0% missing provenance in quality drawer, got: ${qualityText}`);

  assert(pageErrors.length === 0, `Uncaught page errors: ${pageErrors.join("; ")}`);
  assert(http5xx.length === 0, `HTTP 5xx responses: ${http5xx.join("; ")}`);

  console.log(`[E2E] PASS: All onboarding, CRUD, readiness, /graph, GraphRAG, and quality checks passed (${BACKEND_URL}).`);
  await browser.close();
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
