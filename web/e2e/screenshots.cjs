// Screenshots of the README (docs/images/), taken on synthetic data only.
//
//   polisight demo --home /tmp/ps-a --port 8781                                   (first pack)
//   polisight demo --home /tmp/ps-b --port 8782 --pack school_meals_rollout --units 300
//   POLISIGHT_PASSWORD=<demo password> node web/e2e/screenshots.cjs docs/images
//
// The reviewer accepts every finding of the first instance and signs off, so that the
// decision-maker's view can be shown. Use throwaway demonstration instances.
const { chromium } = require("playwright");

const OUT = process.argv[2] || "docs/images";
const FIRST = process.env.POLISIGHT_FIRST_URL || "http://127.0.0.1:8781";
const SECOND = process.env.POLISIGHT_SECOND_URL || "http://127.0.0.1:8782";
const PASSWORD = process.env.POLISIGHT_PASSWORD;
const HEADERS = { "X-Requested-With": "polisight" };

async function signIn(page, base, name) {
  await page.goto(`${base}/#/`);
  await page.fill('input[name="username"]', name);
  await page.fill('input[type="password"]', PASSWORD);
  await page.click('button[type="submit"]');
  await page.waitForSelector('[data-testid="who"]');
}

async function signOut(page) {
  await page.click('[data-testid="sign-out"]');
  await page.waitForSelector('input[name="username"]');
}

async function openTab(page, tab, selector) {
  await page.click(`[data-testid="tab-${tab}"]`);
  await page.waitForSelector(`[data-testid="tab-${tab}"][aria-current="page"]`);
  await page.waitForFunction(() => !/Loading|Chargement/.test(document.querySelector("main").innerText));
  if (selector) await page.waitForSelector(selector);
  await page.waitForTimeout(300);
}

async function openRun(page, tab, selector) {
  await page.click('[data-testid="run-1"] a');
  await openTab(page, tab, selector);
}

(async () => {
  if (!PASSWORD) throw new Error("set POLISIGHT_PASSWORD to the password of the demonstration accounts");
  const browser = await chromium.launch();
  const context = await browser.newContext({
    locale: "en-GB", viewport: { width: 1280, height: 860 }, deviceScaleFactor: 2,
  });
  const page = await context.newPage();
  const shot = (name, full = false) => page.screenshot({ path: `${OUT}/${name}.png`, fullPage: full });

  await signIn(page, FIRST, "analyst");
  await openRun(page, "overview");
  await shot("overview");
  await openTab(page, "structure", "main svg");
  await shot("structure");
  await openTab(page, "dynamics", "main svg");
  await shot("dynamics");
  await signOut(page);

  await signIn(page, FIRST, "reviewer");
  await openRun(page, "findings", "article.finding");
  await shot("review");
  // Accept every finding that awaits a decision, then sign off.
  const doc = await (await page.request.get(`${FIRST}/api/runs/1/findings`)).json();
  for (const finding of doc.findings.filter((f) => f.status === "candidate")) {
    await page.request.post(`${FIRST}/api/runs/1/findings/${finding.id}/review`, {
      headers: HEADERS, data: { decision: "accepted", comment: "", name: "" },
    });
  }
  await page.request.post(`${FIRST}/api/runs/1/signoff`, { headers: HEADERS });
  await signOut(page);

  await signIn(page, FIRST, "decider");
  await page.click('[data-testid="lang-fr"]');
  await openRun(page, "findings", "article.finding");
  await shot("decision-maker-fr");
  await page.click('[data-testid="lang-en"]');
  await signOut(page);

  await signIn(page, SECOND, "analyst");
  // The proposed plan is locked and run, then the first effect is shown with its chart.
  await openRun(page, "advisor", '[data-testid="plan-card"]');
  await shot("advisor");
  if (await page.locator('[data-testid="lock-plan"]').count()) await page.click('[data-testid="lock-plan"]');
  await page.waitForSelector('[data-testid="plan-card"][data-locked="true"]', { timeout: 120000 });
  await openTab(page, "findings", '[data-testid="effect"]');
  await page.evaluate(() => window.scrollTo(0, document.querySelector("article.finding").offsetTop - 80));
  await shot("effect");
  await browser.close();
  console.log(`screenshots written to ${OUT}`);
})().catch((error) => { console.error(error); process.exit(1); });
