// Screenshots of the README (docs/images/), taken on synthetic data only.
//
//   polisight demo --home /tmp/ps-a --port 8781                                   (first pack)
//   polisight demo --home /tmp/ps-b --port 8782 --pack school_meals_rollout --units 300
//   polisight setup --home /tmp/ps/PoliSight --model e4b --yes                    (downloads the model, then tests it)
//   polisight setup --home /tmp/ps/PoliSight --port 8783 --no-browser             (the page of the assistant)
//   POLISIGHT_PASSWORD=<of the first> POLISIGHT_SECOND_PASSWORD=<of the second> POLISIGHT_MODEL_URL=http://127.0.0.1:11434/v1 POLISIGHT_MODEL=gemma4:e4b-it-qat \
//     POLISIGHT_ASSISTANT_URL=<address that the assistant prints> node web/e2e/screenshots.cjs docs/images
//
// The reviewer accepts every finding of the first instance and signs off, so that the
// decision-maker's view can be shown. `POLISIGHT_ONLY=theory` or `planning` takes one picture on the second instance: the
// picture of the theory of change is taken on `clean_air_regulation`, where a document says something of a link. Use throwaway demonstration instances. The model is a real one, on this
// computer: the texts of the pictures are what it wrote, read before they are published. Without a model, or without
// the assistant, their pictures are not taken.
const { chromium } = require("playwright");

const OUT = process.argv[2] || "docs/images";
const FIRST = process.env.POLISIGHT_FIRST_URL || "http://127.0.0.1:8781";
const SECOND = process.env.POLISIGHT_SECOND_URL || "http://127.0.0.1:8782";
const PASSWORD = process.env.POLISIGHT_PASSWORD;
const SECOND_PASSWORD = process.env.POLISIGHT_SECOND_PASSWORD || PASSWORD;
const { POLISIGHT_MODEL_URL: MODEL_URL, POLISIGHT_MODEL: MODEL, POLISIGHT_ASSISTANT_URL: ASSISTANT } = process.env;
const QUESTION = '[data-testid="question"][data-question="EQ1"]';
const HEADERS = { "X-Requested-With": "polisight" };

async function signIn(page, base, name) {
  await page.goto(`${base}/#/`);
  await page.fill('input[name="username"]', name);
  await page.fill('input[type="password"]', base === SECOND ? SECOND_PASSWORD : PASSWORD);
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

/** An evaluation planned before its data, on invented figures. */
async function planning(page, shot) {
  const from = (value, source) => ({ ...(Array.isArray(value) ? { low: value[0], high: value[1] } : { value }), source });
  const file = { id: "jobseekers", shape: "unit_panel", description: "Follow-up of jobseekers", holder: "Employment agency", available: "March 2028", inside: 900,
    outside: 900, groups_inside: 45, groups_outside: 45, before: 4, after: 4, frequency: "quarter", waves: 1, records: [
      { name: "person", label: { en: "Number of the file" }, role: "unit_id", when: "before" }, { name: "quarter", label: { en: "Quarter" }, role: "period", when: "both" },
      { name: "days_worked", label: { en: "Days worked in the quarter" }, role: "outcome", when: "both" }, { name: "first_quarter", label: { en: "Quarter of entry" }, role: "treatment_start", when: "policy" },
      { name: "age", label: { en: "Age" }, role: "covariate", when: "before" }] };
  const version = { id: "V1", name: { en: "By employment office" }, assignment: { mechanism: "place_based" }, files: [file], chosen: { EQ1: "impact.did" }, sizes: [{ indicator: "IND1", kind: "mean",
    spread: from(28, "follow-up of 2024"), matters: from(5, "head of the agency"), alike_next: from([0.6, 0.7], "follow-up of 2024"), alike_far: from(0.2, "follow-up of 2024"), alike_in_group: from(0.05, "follow-up of 2024") }] };
  const everybody = { id: "V2", name: { en: "Everybody at once" }, assignment: { mechanism: "universal" }, files: [{ ...file, outside: 0 }], chosen: {}, sizes: [] };
  const content = { policy: { title: { en: "Training vouchers" }, kind: "programme", timing: { start: "2099-01-01" } },
    evaluation: { indicators: [{ id: "IND1", label: { en: "Days worked in the quarter" }, dataset: "jobseekers", variable: "days_worked", unit: "days", direction: "increase" }],
      questions: [{ id: "EQ1", criterion: "effectiveness", type: "effect_on_outcome", text: { en: "Do training vouchers raise the number of days worked?" }, primary_outcome: "IND1" }] },
    planning: { versions: [version, everybody], retained: "V1", calendar: [], protection: {}, ethics: {} } };
  const { id } = await (await page.request.post(`${SECOND}/api/drafts`, { headers: HEADERS, data: { title: "Training vouchers, next year" } })).json();
  await page.request.put(`${SECOND}/api/drafts/${id}`, { headers: HEADERS, data: { content } });
  await page.goto(`${SECOND}/#/drafts/${id}`);
  await page.click('[data-testid="go-designs"]');
  await page.waitForSelector('[data-testid="smallest"]');
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(200);
  await shot("planning");
}

/** Accepted results placed on the links of the theory of change, then the drawing with its signs. What a document says is
 * placed on the first link that has an assumption; the effect, on the link before its outcome, which it cannot settle. */
async function theory(page, shot) {
  const post = (path, data = {}) => page.request.post(`${SECOND}/api/runs/1/${path}`, { headers: HEADERS, data });
  await signIn(page, SECOND, "analyst");
  const { findings, theory: declared } = await (await page.request.get(`${SECOND}/api/runs/1/theory`)).json();
  const effect = findings.find((f) => f.detected), said = findings.find((f) => f.settles === null), placed = [];
  const last = declared.links.find((l) => declared.nodes.find((n) => n.id === l.target).indicator), first = declared.links.find((l) => l.assumption.en);
  const place = async (link, finding, says, why) => { const { id } = await (await post("theory", { target: `${link.source}>${link.target}`, finding: finding.id, says, why })).json(); placed.push(id); };
  if (said) await place(first, said, "supports", { en: "The decree names the authority that carries out the controls" });
  if (effect) await place(last, effect, "unsettled", { en: "An effect was detected at the end, and it is that of the whole policy" });
  await signOut(page);
  await signIn(page, SECOND, "reviewer");
  for (const id of placed) await post(`theory/${id}/accept`);
  await openRun(page, "policy", '[data-testid="evidence"][data-state="accepted"]');
  await page.evaluate(() => window.scrollTo(0, document.querySelector('[data-testid="theory"]').getBoundingClientRect().top + window.scrollY - 76));
  await page.waitForTimeout(200);
  await shot("theory");
  await signOut(page);
}

/** The analyses of the second instance run and accepted, through its routes: for a single picture. */
async function prepared(page) {
  const run = `${SECOND}/api/runs/1`, post = (path, data = {}) => page.request.post(`${run}/${path}`, { headers: HEADERS, data });
  await signIn(page, SECOND, "analyst");
  const { entries, lock } = await (await page.request.get(`${run}/plan`)).json();
  const { job } = lock ? {} : await (await post("plan", { entries: entries.filter((e) => e.method.startsWith("impact.")) })).json();
  while (job && ["queued", "running"].includes((await (await page.request.get(`${SECOND}/api/jobs/${job}`)).json()).status)) await page.waitForTimeout(500);
  await signOut(page);
  await signIn(page, SECOND, "reviewer");
  const doc = await (await page.request.get(`${run}/findings`)).json();
  const checklist = Object.fromEntries(Object.keys(doc.checklist ?? {}).map((item) => [item, { answer: "yes" }]));
  for (const finding of doc.findings.filter((f) => f.status === "candidate")) await post(`findings/${finding.id}/review`, { decision: "accepted", comment: "", name: "", ...(finding.impact ? { checklist } : {}) });
  await post("signoff");
  await signOut(page);
}

(async () => {
  if (!PASSWORD) throw new Error("set POLISIGHT_PASSWORD to the password of the demonstration accounts");
  const browser = await chromium.launch();
  const context = await browser.newContext({
    locale: "en-GB", viewport: { width: 1280, height: 860 }, deviceScaleFactor: 2,
  });
  const page = await context.newPage();
  const shot = (name, full = false) => page.screenshot({ path: `${OUT}/${name}.png`, fullPage: full });

  if (process.env.POLISIGHT_ONLY === "planning") {
    await signIn(page, SECOND, "analyst");
    await planning(page, shot);
    return browser.close();
  }
  if (process.env.POLISIGHT_ONLY === "theory") {
    await prepared(page);
    await theory(page, shot);
    return browser.close();
  }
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
  await openRun(page, "advisor", '[data-testid="advisor-designs"]');
  await shot("advisor");
  await openTab(page, "plan", '[data-testid="plan-entry"]');
  await shot("plan");
  if (await page.locator('[data-testid="lock-plan"]').count()) await page.click('[data-testid="lock-plan"]');
  await page.waitForSelector('[data-testid="plan-card"][data-locked="true"]', { timeout: 120000 });
  await openTab(page, "findings", '[data-testid="effect"]');
  await page.evaluate(() => window.scrollTo(0, document.querySelector("article.finding").offsetTop - 80));
  await shot("effect");
  await page.evaluate(() => window.scrollTo(0, 0));

  // A study declared on screen, from an invented file.
  const row = (i) => [`${1000 + i}`, `Person ${i % 90}`, ["North", "South", "Coast"][i % 3], 18 + ((i * 7) % 40), ["yes", "no"][i % 2],
    ["yes", "no", "yes"][i % 3], (i * 13) % 11].join(",");
  const rows = ["File number,Name,Region,Age,Training offered,Employed after one year,Months of unemployment before",
    ...Array.from({ length: 240 }, (_, i) => row(i))];
  await page.goto(`${SECOND}/#/`);
  await page.click('[data-testid="new-study-button"]');
  await page.fill('[data-testid="guided-study"] input[name="title"]', "Training for jobseekers");
  await page.click('[data-testid="guided-study"] button[type="submit"]');
  await page.click('[data-testid="go-files"]');
  await page.setInputFiles('[data-testid="send-files"]', { name: "register.csv", mimeType: "text/csv", buffer: Buffer.from(rows.join("\n")) });
  await page.locator('[data-testid="shape"]').selectOption("register");
  await page.click('[data-testid="go-columns"]');
  await page.click('[data-testid="read-columns"]');
  await page.waitForSelector('[data-testid="column"]');
  for (const [header, role] of [["Region", "equity_dimension"], ["Age", "covariate"], ["Training offered", "treatment"],
    ["Employed after one year", "outcome"]]) {
    await page.locator(`[data-header="${header}"] td:nth-child(6) select`).selectOption(role);
  }
  await page.click('[data-testid="show-values"]');
  await page.waitForFunction(() => document.querySelector('[data-header="Region"] small').innerText.includes("("));
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(200);
  await shot("builder");
  await planning(page, shot);
  await signOut(page);

  // A reviewer decides on what can be accepted; the decision-maker then reads the answers by question.
  await signIn(page, SECOND, "reviewer");
  const second = await (await page.request.get(`${SECOND}/api/runs/1/findings`)).json();
  const checklist = Object.fromEntries(Object.keys(second.checklist ?? {}).map((item) => [item, { answer: "yes" }]));
  for (const finding of second.findings.filter((f) => f.status === "candidate")) {
    await page.request.post(`${SECOND}/api/runs/1/findings/${finding.id}/review`, {
      headers: HEADERS, data: { decision: "accepted", comment: "", name: "", ...(finding.impact ? { checklist } : {}) },
    });
  }
  await page.request.post(`${SECOND}/api/runs/1/signoff`, { headers: HEADERS });
  await signOut(page);
  await theory(page, shot);
  const toQuestion = () => page.evaluate((card) => window.scrollTo(0, document.querySelector(card).getBoundingClientRect().top + window.scrollY - 76), QUESTION);
  await page.setViewportSize({ width: 1280, height: 1000 });
  if (MODEL_URL && MODEL) {
    await signIn(page, SECOND, "admin");
    await page.request.put(`${SECOND}/api/admin/llm`, { headers: HEADERS, data: { base_url: MODEL_URL, model: MODEL, embedding_model: "" } });
    await signOut(page);
    await signIn(page, SECOND, "reviewer");
    await openRun(page, "questions", '[data-testid="reading"]');
    await page.click('[data-testid="draft-readings"]');
    await page.waitForSelector(`${QUESTION} [data-testid="reading-draft"]`, { timeout: 1200000 });
    await toQuestion();
    await shot("draft");
    console.log(`draft: ${await page.innerText(QUESTION)}`);
    while (await page.locator('[data-testid="reading-draft"][data-state="draft"] [data-testid="accept-text"]').count()) {
      const before = await page.locator('[data-testid="reading-draft"][data-state="draft"]').count();
      await page.locator('[data-testid="reading-draft"][data-state="draft"] [data-testid="accept-text"]').first().click();
      await page.waitForFunction((n) => document.querySelectorAll('[data-testid="reading-draft"][data-state="draft"]').length < n, before);
    }
    await signOut(page);
  }
  await signIn(page, SECOND, "decider");
  await openRun(page, "questions", '[data-testid="reading"]');
  await toQuestion();
  await shot("questions");
  if (ASSISTANT) {
    await page.goto(ASSISTANT);
    await page.waitForSelector('[data-testid="verdicts"]');
    await page.setViewportSize({ width: 1280, height: 860 });
    await shot("assistant");
  }
  await browser.close();
  console.log(`screenshots written to ${OUT}`);
})().catch((error) => { console.error(error); process.exit(1); });
