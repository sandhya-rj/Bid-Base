import { createRequire } from "node:module";
import fs from "node:fs";
import path from "node:path";

const require = createRequire(path.resolve("frontend/package.json"));
const { chromium } = require("@playwright/test");

const FRONTEND_URL = "http://127.0.0.1:3005";
const OUT_DIR = path.resolve("docs/design/screenshots");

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

async function main() {
  fs.mkdirSync(OUT_DIR, { recursive: true });
  const browser = await chromium.launch({
    headless: true,
    executablePath: resolveChromiumExecutable(),
  });
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await context.newPage();

  const consoleErrors = [];
  const pageErrors = [];
  const http5xx = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") {
      const text = msg.text();
      if (!text.includes("status of 404 (Not Found)")) {
        consoleErrors.push(text);
      }
    }
  });
  page.on("pageerror", (err) => {
    pageErrors.push(String(err));
  });
  page.on("response", (res) => {
    if (res.status() >= 500) {
      http5xx.push(`${res.status()} ${res.url()}`);
    }
  });

  await page.goto(FRONTEND_URL, { waitUntil: "networkidle" });
  await page.waitForSelector('[data-testid="auth-login-tab"]', { timeout: 15000 });

  await page.screenshot({
    path: path.join(OUT_DIR, "bidbase_auth_1440.png"),
    fullPage: false,
  });

  const authCss = await page.evaluate(() => {
    const body = getComputedStyle(document.body);
    const btn = document.querySelector('[data-testid="auth-submit"]');
    const btnCss = btn ? getComputedStyle(btn) : null;
    return {
      bodyBg: body.backgroundColor,
      bodyColor: body.color,
      bodyFontFamily: body.fontFamily,
      primaryBtnBg: btnCss ? btnCss.backgroundColor : null,
      primaryBtnRadius: btnCss ? btnCss.borderRadius : null,
    };
  });

  // Register a fresh test user for authenticated workbench capture
  const ts = Date.now();
  await page.click('[data-testid="auth-register-tab"]');
  await page.fill('[data-testid="auth-fullname"]', "Visual Audit User");
  await page.fill('[data-testid="auth-workspace"]', `Audit Workspace ${ts}`);
  await page.fill('[data-testid="auth-email"]', `audit_${ts}@example.com`);
  await page.fill('[data-testid="auth-password"]', "BidBaseAudit2026!");
  await page.click('[data-testid="auth-submit"]');

  await page.waitForSelector("aside", { timeout: 15000 });
  await page.waitForLoadState("networkidle");

  await page.screenshot({
    path: path.join(OUT_DIR, "bidbase_workbench_1440.png"),
    fullPage: false,
  });

  const workbenchCss = await page.evaluate(() => {
    const aside = document.querySelector("aside");
    const asideCss = aside ? getComputedStyle(aside) : null;
    const card = document.querySelector("main .rounded-card");
    const cardCss = card ? getComputedStyle(card) : null;
    const h1 = document.querySelector("h1");
    const h1Css = h1 ? getComputedStyle(h1) : null;
    return {
      sidebarBg: asideCss ? asideCss.backgroundColor : null,
      sidebarWidth: asideCss ? asideCss.width : null,
      cardBg: cardCss ? cardCss.backgroundColor : null,
      cardBorderColor: cardCss ? cardCss.borderColor : null,
      cardRadius: cardCss ? cardCss.borderRadius : null,
      h1FontSize: h1Css ? h1Css.fontSize : null,
      h1Color: h1Css ? h1Css.color : null,
    };
  });

  await page.click('[data-testid="nav-company"]');
  await page.waitForLoadState("networkidle");
  await page.waitForTimeout(400);

  await page.screenshot({
    path: path.join(OUT_DIR, "bidbase_company_1440.png"),
    fullPage: false,
  });

  await browser.close();

  const assertions = [
    ["authCss.bodyBg", authCss.bodyBg, "rgb(250, 249, 246)"],
    ["authCss.bodyColor", authCss.bodyColor, "rgb(28, 25, 23)"],
    ["authCss.primaryBtnBg", authCss.primaryBtnBg, "rgb(28, 25, 23)"],
    ["authCss.primaryBtnRadius", authCss.primaryBtnRadius, "2px"],
    ["workbenchCss.sidebarBg", workbenchCss.sidebarBg, "rgb(250, 250, 250)"],
    ["workbenchCss.sidebarWidth", workbenchCss.sidebarWidth, "240px"],
    ["workbenchCss.cardBg", workbenchCss.cardBg, "rgb(255, 255, 255)"],
    ["workbenchCss.cardRadius", workbenchCss.cardRadius, "2px"],
  ];
  const mismatches = assertions.filter(([, actual, expected]) => actual !== expected);

  const summary = {
    url: FRONTEND_URL,
    viewport: "1440x900",
    consoleErrors,
    pageErrors,
    http5xx,
    authCss,
    workbenchCss,
    mismatches,
  };
  console.log(JSON.stringify(summary, null, 2));

  if (consoleErrors.length > 0 || pageErrors.length > 0 || http5xx.length > 0 || mismatches.length > 0) {
    process.exitCode = 1;
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
