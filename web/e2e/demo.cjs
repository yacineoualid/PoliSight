// End-to-end test of the demonstration study, in English and in French.
// Started by tests/test_e2e.py, which runs the server on synthetic data and passes:
//   BASE_URL, DATA_DIR, PASSWORD, STUB_URL and optionally SHOTS (a directory for screenshots).
// Prints one JSON line of aggregate results; exits 1 on the first failed expectation.
const { chromium } = require("playwright");

const { BASE_URL, DATA_DIR, PASSWORD, STUB_URL, SHOTS } = process.env;
const results = { requests: 0, foreign_requests: [], page_errors: [], steps: [] };

function expect(condition, message) {
  if (!condition) throw new Error(`expectation failed: ${message}`);
  results.steps.push(message);
}

async function signIn(page, name) {
  await page.goto(`${BASE_URL}/#/`);
  await page.fill('input[name="username"]', name);
  await page.fill('input[name="password"]', PASSWORD);
  await page.click('button[type="submit"]');
  await page.waitForSelector('[data-testid="who"]');
}

async function signOut(page) {
  await page.click('[data-testid="sign-out"]');
  await page.waitForSelector('input[name="username"]');
}

async function shot(page, name) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true });
}

async function openTab(page, name) {
  await page.click(`[data-testid="tab-${name}"]`);
  await page.waitForSelector(`[data-testid="tab-${name}"][aria-current="page"]`);
}

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ locale: "en-GB", viewport: { width: 1280, height: 900 } });
  const page = await context.newPage();
  page.on("request", (request) => {
    results.requests += 1;
    const url = request.url();
    if (!url.startsWith(BASE_URL) && !url.startsWith("data:")) results.foreign_requests.push(url);
  });
  page.on("pageerror", (error) => results.page_errors.push(String(error)));

  // ---- administrator: accounts, and a model server inside the network only ---------
  await signIn(page, "admin");
  expect(await page.getAttribute("html", "lang") === "en", "the interface starts in English");
  await page.waitForSelector('[data-testid="users"] tbody tr');
  expect(await page.locator('[data-testid="users"] tbody tr').count() === 4, "four accounts are listed");
  await openTab(page, "llm");
  await page.fill('input[name="base_url"]', "http://8.8.8.8:11434/v1");
  await page.fill('input[name="model"]', "gemma3");
  await page.click('[data-testid="llm-save"]');
  await page.waitForSelector('[data-testid="llm-error"]');
  expect(true, "a model server outside the network is refused");
  await page.fill('input[name="base_url"]', STUB_URL);
  await page.fill('input[name="model"]', "stub");
  await page.click('[data-testid="llm-save"]');
  await page.waitForSelector('[data-testid="llm-current"] code');
  expect(true, "a model server on the loopback interface is accepted");
  await signOut(page);

  // ---- analyst: study, run, every analytic view, drafts ----------------------------
  await signIn(page, "analyst");
  await page.click('[data-testid="new-study-button"]');
  await page.fill('[data-testid="new-study"] input[name="title"]', "Demonstration study");
  await page.fill('[data-testid="new-study"] input[name="data_dir"]', "/etc");
  await page.click('[data-testid="new-study"] button[type="submit"]');
  await page.waitForSelector('[data-testid="new-study"] [role="alert"]');
  expect(true, "a data directory outside the declared roots is refused");
  await page.fill('[data-testid="new-study"] input[name="data_dir"]', DATA_DIR);
  await page.click('[data-testid="new-study"] button[type="submit"]');
  await page.waitForSelector('[data-testid="study-1"]');
  await page.click('[data-testid="study-1"] [data-testid="start-run"]');
  await page.waitForSelector('[data-testid="job-progress"]');
  await page.waitForSelector('[data-testid="run-1"] a', { timeout: 300000 });
  expect(true, "the analyst creates a study and a run finishes");
  await page.click('[data-testid="run-1"] a');
  await page.waitForSelector(".tiles");
  const units = await page.locator(".tile strong").first().innerText();
  expect(Number(units.replace(/\D/g, "")) > 100, "the overview shows the number of units");
  for (const [tab, selector] of [["quality", ".table-card"], ["structure", ".chart svg"], ["atypical", ".table-card"],
    ["dynamics", ".chart svg"], ["text", ".chart svg"], ["findings", '[data-testid="finding-F-0001"]'],
    ["reports", ".reports a"]]) {
    await openTab(page, tab);
    await page.waitForSelector(selector);
    await shot(page, `en-${tab}`);
  }
  expect(true, "every view of the run renders for the analyst");
  await openTab(page, "structure");
  await page.locator(".chart svg g").first().hover();
  expect(await page.locator(".tooltip").count() === 1, "a chart shows a value on hover");
  await openTab(page, "findings");
  expect(await page.locator('[data-testid="accept"]').count() === 0, "an analyst cannot validate a finding");
  const report = await page.request.get(`${BASE_URL}/api/runs/1/reports/report_fr.html`);
  expect(report.status() === 200 && report.headers()["x-content-sha256"].length === 64,
    "a report downloads with its checksum");
  await signOut(page);

  // ---- decision-maker: nothing before the review is signed off ---------------------
  await signIn(page, "decider");
  await page.waitForSelector('[data-testid="no-studies"]');
  expect(true, "a decision-maker sees no run before sign-off");
  await signOut(page);

  // ---- reviewer, in French: rename, accept, reject, sign off -----------------------
  await signIn(page, "reviewer");
  await page.click('[data-testid="lang-fr"]');
  expect(await page.getAttribute("html", "lang") === "fr", "the interface switches to French");
  expect((await page.innerText("h1")).includes("Études"), "page titles are in French");
  await page.click('[data-testid="run-1"] a');
  await openTab(page, "findings");
  await page.waitForSelector('[data-testid="finding-F-0001"]');
  expect((await page.innerText('[data-testid="finding-F-0001"] .statement')).includes("unités"),
    "statements of findings are shown in French");
  expect(await page.isDisabled('[data-testid="sign-off"]'), "sign-off is closed while decisions are pending");
  const candidates = await page.locator('[data-status="candidate"]').evaluateAll(
    (cards) => cards.map((card) => card.getAttribute("data-testid")));
  expect(candidates.length > 3, "candidates await the reviewer");
  for (const [index, id] of candidates.entries()) {
    const card = page.locator(`[data-testid="${id}"]`);
    if (index === 1) await card.locator('[data-testid="review-name"]').fill("Jeunes entreprises de services");
    if (index === candidates.length - 1) {
      await card.locator('[data-testid="review-comment"]').fill("non reconnu sur le terrain");
      await card.locator('[data-testid="reject"]').click();
    } else {
      await card.locator('[data-testid="accept"]').click();
    }
    await page.waitForSelector(`[data-testid="${id}"]:not([data-status="candidate"])`);
  }
  expect(await page.locator('[data-status="validated"]').count() === candidates.length - 1,
    "accepted findings become validated");
  expect((await page.innerText(`[data-testid="${candidates[1]}"] [data-testid="finding-name"]`))
    === "Jeunes entreprises de services", "the name given by the reviewer is shown");
  await shot(page, "fr-review");
  await page.click('[data-testid="sign-off"]');
  await page.waitForSelector('[data-testid="signoff-panel"] >> text=Revue signée par reviewer');
  expect(true, "the reviewer signs off the review");
  await signOut(page);

  // ---- analyst: drafts from validated findings, second run, comparison -------------
  await signIn(page, "analyst");
  await page.click('[data-testid="run-1"] a');
  await openTab(page, "insights");
  await page.waitForSelector('[data-testid="no-drafts"]');
  await page.click('[data-testid="generate"]');
  await page.waitForSelector('[data-testid="draft"]', { timeout: 120000 });
  const drafted = await page.locator('[data-testid="draft"][data-state="draft"]').count();
  expect(drafted > 1, "drafts are generated by the local model server and marked as drafts");
  await page.goto(`${BASE_URL}/#/`);
  await page.click('[data-testid="study-1"] [data-testid="start-run"]');
  await page.waitForSelector('[data-testid="run-2"] a', { timeout: 300000 });
  await page.click('[data-testid="run-2"] a');
  await openTab(page, "compare");
  await page.selectOption('[data-testid="compare-select"]', "1");
  await page.waitForSelector('[data-testid="comparison"] .tiles');
  expect(true, "two runs are compared, with the agreement of their segmentations");
  await shot(page, "fr-compare");

  // Preparation of an impact evaluation: its own tab, labelled, and no estimate without
  // a comparison pool and an outcome after entry (this study has neither).
  await openTab(page, "impact");
  await page.waitForSelector('[data-testid="impact-conditions"]');
  const impactLabel = await page.innerText('[data-testid="impact-label"]');
  expect(impactLabel.includes("Séparée des constats exploratoires"), "the impact tab opens under its label");
  expect(await page.locator('[data-testid="impact-none"]').count() === 1
    && await page.locator('[data-testid="impact-estimates"]').count() === 0,
  "no estimate is shown without a comparison pool and an outcome after entry");
  expect(await page.locator('[data-testid="impact-conditions"] tr[data-status="not_met"]').count() >= 3,
    "the missing conditions are listed");
  await shot(page, "fr-impact");

  // Design advisor: verdicts from a table of rules, with what is missing; no effect is estimated.
  await openTab(page, "advisor");
  await page.waitForSelector('[data-testid="advisor-designs"]');
  const advisorNote = await page.innerText('[data-testid="advisor-note"]');
  expect(advisorNote.includes("Aucun effet n'est estimé ici"), "the advisor says that it estimates nothing");
  expect(await page.locator('[data-testid="advisor-designs"] tr[data-design="structure.exploratory"][data-verdict="F"]').count() === 1,
    "the exploratory structure is feasible on a unit registry");
  expect(await page.locator('[data-testid="advisor-designs"] tr[data-design="impact.matching"][data-verdict="N"]').count() === 1,
    "matching is not feasible without a comparison pool, and the advisor says what would change it");
  expect(await page.locator('[data-testid="advisor-undeclared"]').count() === 1,
    "fields left undeclared in the intake are listed as unknown");
  await shot(page, "fr-advisor");
  await signOut(page);

  // ---- reviewer: a draft is accepted, another rejected -----------------------------
  await signIn(page, "reviewer");
  await page.click('[data-testid="run-1"] a');
  await openTab(page, "insights");
  await page.waitForSelector('[data-testid="draft"]');
  await page.locator('[data-testid="accept-draft"]').first().click();
  await page.waitForSelector('[data-testid="draft"][data-state="accepted"]');
  await page.locator('[data-testid="reject-draft"]').first().click();
  await page.waitForSelector('[data-testid="draft"][data-state="rejected"]');
  await signOut(page);

  // ---- decision-maker, in French: validated content only ---------------------------
  await signIn(page, "decider");
  await page.waitForSelector('[data-testid="run-1"] a');
  expect(await page.locator('[data-testid="run-2"]').count() === 0, "a run without sign-off stays hidden");
  await page.click('[data-testid="run-1"] a');
  await page.waitForSelector(".tiles");
  for (const hidden of ["quality", "compare", "impact", "advisor"]) {
    expect(await page.locator(`[data-testid="tab-${hidden}"]`).count() === 0, `no ${hidden} view for a decision-maker`);
  }
  await openTab(page, "findings");
  await page.waitForSelector('[data-status="validated"]');
  const statuses = await page.locator(".finding").evaluateAll((cards) => cards.map((c) => c.getAttribute("data-status")));
  expect(statuses.length === candidates.length - 1 && statuses.every((s) => s === "validated"),
    "the decision-maker sees validated findings only");
  expect(await page.locator('[data-testid="accept"]').count() === 0, "a decision-maker cannot review");
  await openTab(page, "insights");
  await page.waitForSelector('[data-testid="draft"]');
  expect(await page.locator('[data-testid="draft"]').count() === 1, "the decision-maker sees accepted texts only");
  expect((await page.innerText('[data-testid="draft-banner"]')).includes("acceptés par un expert"),
    "the status of the texts is stated in French");
  await openTab(page, "reports");
  await page.waitForSelector('[data-testid="reviewed-reports"] a');
  const reviewed = await page.request.get(`${BASE_URL}/api/runs/1/reviewed-reports/report_fr.html`);
  expect(reviewed.status() === 200 && (await reviewed.text()).includes("Jeunes entreprises de services"),
    "the decision-maker downloads the report written after the review, with the reviewer's name for a segment");
  const first = await page.request.get(`${BASE_URL}/api/runs/1/reports/report_fr.html`);
  expect(first.status() === 403, "the report written before the review stays closed to a decision-maker");
  await openTab(page, "dynamics");
  await page.waitForSelector(".chart svg");
  await shot(page, "fr-decider");
  await page.click('[data-testid="lang-en"]');
  expect((await page.innerText('[data-testid="tab-dynamics"]')) === "Dynamics", "the interface switches back to English");
  await signOut(page);

  // ---- administrator: the audit log holds the whole story --------------------------
  await signIn(page, "admin");
  await openTab(page, "audit");
  await page.waitForSelector('[data-testid="audit"] tbody tr');
  expect((await page.innerText('[data-testid="audit"]')).includes("login"), "the audit log is shown to the administrator");
  const log = await (await page.request.get(`${BASE_URL}/api/admin/audit?limit=500`)).text();
  for (const action of ["run_signed_off", "finding_reviewed", "draft_accepted", "vault_access", "export"]) {
    expect(log.includes(action), `the audit log records ${action}`);
  }
  expect(!log.includes("Jeunes entreprises") && !log.includes("non reconnu"), "the audit log holds no content");

  expect(results.foreign_requests.length === 0, "no request left the application's own origin");
  expect(results.page_errors.length === 0, "no script error in the page");
  await browser.close();
  console.log(JSON.stringify({ ok: true, steps: results.steps.length, requests: results.requests,
    foreign_requests: 0, page_errors: 0 }));
})().catch((error) => {
  console.error(String(error && error.stack ? error.stack : error));
  console.error(JSON.stringify({ ok: false, steps: results.steps, foreign: results.foreign_requests,
    page_errors: results.page_errors }));
  process.exit(1);
});
