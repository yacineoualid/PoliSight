// End-to-end test of effects: a plan is locked and run, an effect is reviewed with its
// checklist, a result that is not credible is shown and cannot be accepted.
// Started by tests/test_e2e.py: BASE_URL, DATA_DIR (trial), DATA_DIR_2 (training), DATA_DIR_3 (meals),
// DATA_DIR_4 (grant), DATA_DIR_5 (regulation), PASSWORD, SHOTS.
const { chromium } = require("playwright");

const { BASE_URL, DATA_DIR, DATA_DIR_2, DATA_DIR_3, DATA_DIR_4, DATA_DIR_5, PASSWORD, SHOTS } = process.env;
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

/** Answer every question of an effect. The findings are loaded after the tab opens: wait for them. */
async function answerChecklist(card) {
  const questions = card.locator('[data-testid="checklist"] select');
  await questions.first().waitFor();
  for (const select of await questions.all()) await select.selectOption("yes");
}

async function study(page, title, pack, data, number) {
  await page.goto(`${BASE_URL}/#/`);
  await page.click('[data-testid="new-study-button"]');
  await page.fill('[data-testid="new-study"] input[name="title"]', title);
  await page.selectOption('[data-testid="new-study"] select', pack);
  await page.fill('[data-testid="new-study"] input[name="data_dir"]', data);
  await page.click('[data-testid="new-study"] button[type="submit"]');
  await page.click(`[data-testid="study-${number}"] [data-testid="start-run"]`);
  await page.waitForSelector(`[data-testid="run-${number}"] a`, { timeout: 300000 });
  await page.click(`[data-testid="run-${number}"] a`);
  await openTab(page, "plan");
  await page.waitForSelector('[data-testid="plan-card"][data-locked="false"]');
  await page.click('[data-testid="lock-plan"]');
  await page.waitForSelector('[data-testid="plan-card"][data-locked="true"]', { timeout: 120000 });
  expect(await page.locator('[data-testid="lock-plan"]').count() === 0, `${pack}: a locked plan is not offered again`);
  await openTab(page, "findings");
  await page.waitForSelector('[data-testid="effect"]');
}

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ locale: "en-GB", viewport: { width: 1280, height: 900 } });
  const page = await context.newPage();
  page.on("request", (request) => {
    results.requests += 1;
    if (!request.url().startsWith(BASE_URL) && !request.url().startsWith("data:")) results.foreign_requests.push(request.url());
  });
  page.on("pageerror", (error) => results.page_errors.push(String(error)));

  await signIn(page, "analyst");
  await study(page, "Reminder letter", "reminder_letter_trial", DATA_DIR, 1);
  expect(await page.locator('[data-testid="effect"] svg').count() >= 3, "each effect is drawn with its interval");
  await study(page, "Training", "training_jobseekers", DATA_DIR_2, 2);
  const broken = page.locator('.finding[data-status="not_credible"]');
  expect(await broken.count() >= 1, "a result that is not credible is shown");
  expect(await broken.first().locator('[data-testid="not-credible"]').count() === 1, "and says so");
  await broken.first().scrollIntoViewIfNeeded();
  expect(await page.locator('[data-design="impact.did"]').count() >= 1, "the second design of the plan is shown as well");
  await shot(page, "not-credible");

  // Studies without a list of units: no segments, a planned method, and the chart of its design.
  await study(page, "School meals", "school_meals_rollout", DATA_DIR_3, 3);
  const entries = page.locator('[data-design="impact.staggered"]').first();
  expect(await entries.locator("figure.chart:not(.quiet) svg").count() === 1, "effects by period since entry are drawn");
  await entries.locator("figure.chart:not(.quiet) svg g").nth(8).hover();
  expect(await entries.locator(".tooltip").count() === 1, "a period shows its figures on hover");
  await entries.scrollIntoViewIfNeeded();
  await shot(page, "staggered");
  await study(page, "Study grant", "study_grant_threshold", DATA_DIR_4, 4);
  const cutoff = page.locator('[data-design="impact.rd"]').first();
  expect(await cutoff.locator("figure.chart:not(.quiet) svg").count() >= 1, "the outcome around the cut-off is drawn");
  expect((await cutoff.innerText()).includes("centred on the corrected value"), "the interval says what it is centred on");
  await shot(page, "discontinuity");
  // The same study says what another threshold would do.
  const rule = page.locator('[data-testid="simulation"]').first();
  await page.waitForSelector('[data-testid="composition"] tbody tr');
  expect(await rule.locator('[data-testid="composition"] tbody tr').count() >= 5, "who would enter is described by group");
  expect((await page.locator('.finding:has([data-testid="simulation"])').first().innerText()).includes("Static simulation"),
    "a simulation says that nobody changes behaviour");
  await rule.scrollIntoViewIfNeeded();
  await shot(page, "simulation");
  await openTab(page, "plan");
  expect((await page.locator('[data-testid="waiting"]').innerText()).includes("Cost-effectiveness"),
    "the cost analysis waits for a reviewer to accept the effect");
  // A policy on places: two designs on districts, and the national series.
  await study(page, "Clean air", "clean_air_regulation", DATA_DIR_5, 5);
  const control = page.locator('[data-design="impact.synthetic_control"]').first();
  expect(await control.locator("figure.chart:not(.quiet) svg path").count() === 2, "the treated places and their comparison are drawn");
  await control.locator("figure.chart:not(.quiet) svg").last().hover();
  expect((await control.locator(".tooltip").innerText()).includes("Weighted average"), "a period shows both values on hover");
  await control.locator('[data-testid="weights"] summary').click();
  expect(await control.locator('[data-testid="weights"] tbody tr').count() >= 3, "the comparison places are listed with their weights");
  const apart = control.locator('tr[data-verdict="not_applicable"]');
  expect(await apart.count() === 1 && (await apart.innerText()).includes("not applicable"),
    "a check that does not apply is not shown as failed");
  const series = page.locator('[data-design="impact.its"]').first();
  expect(await series.locator("figure.chart:not(.quiet) svg path").count() === 2, "the series and its projection are drawn");
  await shot(page, "places");
  await signOut(page);

  await signIn(page, "reviewer");
  await page.click('[data-testid="run-2"] a');
  await openTab(page, "findings");
  await page.waitForSelector('.finding[data-status="not_credible"]');
  expect(await page.locator('.finding[data-status="not_credible"] [data-testid="accept"]').count() === 0,
    "a reviewer cannot accept a result that is not credible");
  await page.goto(`${BASE_URL}/#/`);
  await page.click('[data-testid="run-1"] a');
  await openTab(page, "findings");
  const card = page.locator('.finding:has([data-testid="effect"])').first();
  const id = await card.getAttribute("data-testid");
  expect(await card.locator('[data-testid="accept"]').isDisabled(), "an effect cannot be accepted before its checklist");
  await answerChecklist(card);
  await shot(page, "effect-review");
  await card.locator('[data-testid="accept"]').click();
  await page.waitForSelector(`[data-testid="${id}"][data-status="validated"]`);
  expect(true, "an effect is accepted once its checklist is answered");
  while (await page.locator('.finding[data-status="candidate"]').count() > 0) {
    const next = page.locator('.finding[data-status="candidate"]').first();
    const name = await next.getAttribute("data-testid");
    await next.locator('[data-testid="reject"]').click();
    await page.waitForSelector(`[data-testid="${name}"][data-status="rejected"]`);
  }
  await page.click('[data-testid="sign-off"]');
  await page.waitForFunction(() => !document.querySelector('[data-testid="sign-off"]'));
  // The effect of the school meals is accepted: the cost analyses that waited can run.
  await page.goto(`${BASE_URL}/#/`);
  await page.click('[data-testid="run-3"] a');
  await openTab(page, "findings");
  const meals = page.locator('.finding:has([data-design="impact.staggered"])').first();
  await answerChecklist(meals);
  await meals.locator('[data-testid="accept"]').click();
  await page.waitForSelector('.finding[data-status="validated"]');
  await signOut(page);
  await signIn(page, "analyst");
  await page.click('[data-testid="run-3"] a');
  await openTab(page, "plan");
  await page.click('[data-testid="continue-plan"]');
  await page.waitForFunction(() => !document.querySelector('[data-testid="waiting"]'), null, { timeout: 120000 });
  await openTab(page, "findings");
  await page.waitForSelector('[data-testid="cost"]');
  const costs = page.locator('.finding:has([data-testid="cost"])');
  expect(await costs.count() === 2, "cost-effectiveness and cost-benefit are shown");
  expect((await costs.first().innerText()).includes("per point of attendance"), "the cost of one unit of outcome is given in words");
  expect(await costs.first().locator("figure.chart:not(.quiet) svg").count() === 1, "costs are drawn by year");
  await costs.first().scrollIntoViewIfNeeded();
  await shot(page, "costs");
  await signOut(page);

  await signIn(page, "decider");
  await page.click('[data-testid="run-1"] a');
  await openTab(page, "findings");
  await page.click('[data-testid="lang-fr"]');
  await page.waitForSelector('[data-testid="effect"]');
  const shown = await page.innerText(".finding");
  expect(await page.locator(".finding").count() === 1 && shown.includes("expérience randomisée")
    && shown.includes("intervalle à 95 %"), "the decision-maker sees the accepted effect with its design and interval");
  await shot(page, "fr-effect-decider");

  expect(results.foreign_requests.length === 0, "no request left the application's own origin");
  expect(results.page_errors.length === 0, "no script error in the page");
  await browser.close();
  console.log(JSON.stringify({ ok: true, steps: results.steps.length, foreign_requests: 0, page_errors: 0 }));
})().catch((error) => {
  console.error(String(error && error.stack ? error.stack : error));
  console.error(JSON.stringify({ ok: false, steps: results.steps, page_errors: results.page_errors }));
  process.exit(1);
});
