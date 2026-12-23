// End-to-end test of the texts by evaluation question: written by PoliSight, drafted by the local model, decided on
// by a reviewer, read by a decision-maker in both languages.
// Started by tests/test_e2e.py on a reviewed run: BASE_URL, PASSWORD, STUB_URL, SHOTS.
const { chromium } = require("playwright");

const { BASE_URL, PASSWORD, STUB_URL, SHOTS } = process.env;
const results = { foreign_requests: [], page_errors: [], steps: [] };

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

async function openQuestions(page) {
  await page.click('[data-testid="run-1"] a');
  await page.click('[data-testid="tab-questions"]');
  await page.waitForSelector('[data-testid="reading"]');
}

const question = (page, id) => page.locator(`[data-testid="question"][data-question="${id}"]`);
const section = (page, id, name) => question(page, id).locator(`[data-testid="reading-section"][data-section="${name}"]`);

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ locale: "en-GB", viewport: { width: 1280, height: 900 } });
  const page = await context.newPage();
  page.on("request", (request) => {
    if (!request.url().startsWith(BASE_URL) && !request.url().startsWith("data:")) results.foreign_requests.push(request.url());
  });
  page.on("pageerror", (error) => results.page_errors.push(String(error)));

  // Without a model, each question has its text.
  await signIn(page, "decider");
  await openQuestions(page);
  expect((await section(page, "EQ1", "brief").innerText()).includes("No effect was detected"), "PoliSight answers in brief without a model");
  expect((await section(page, "EQ1", "brief").innerText()).includes("95 % interval"), "the method and the interval follow the sentence");
  expect((await section(page, "EQ1", "certainty").innerText()).includes("With reservations"), "how sure we are is said on a scale");
  expect(await page.locator('[data-testid="ask-model"], [data-testid="points"]').count() === 0, "a decision-maker is offered no draft and no list");
  await shot(page, "reading-by-rules");
  await signOut(page);

  await signIn(page, "admin");
  await page.click('[data-testid="tab-llm"]');
  await page.fill('input[name="base_url"]', STUB_URL);
  await page.fill('input[name="model"]', "stub");
  await page.click('[data-testid="llm-save"]');
  await page.waitForSelector('[data-testid="llm-current"] code');
  await signOut(page);

  await signIn(page, "analyst");
  await openQuestions(page);
  await page.click('[data-testid="draft-readings"]');
  await page.waitForSelector('[data-testid="reading-draft"]', { timeout: 60000 });
  expect(await question(page, "EQ1").locator('[data-testid="reading-draft"]').count() === 3, "the model words three sections");
  expect(await page.locator('[data-testid="read-closely"]').count() === 0, "a server that was declared has no verdict");
  // The same page when the test of a personal computer asked for a close reading.
  await page.route("**/api/me", async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...await response.json(), model_verdicts: { texts: "close" } } });
  });
  await page.reload();
  await page.waitForSelector('[data-testid="read-closely"]');
  expect(await question(page, "EQ1").locator('[data-testid="read-closely"]').count() === 3, "the verdict of a computer is written next to each draft");
  await page.unroute("**/api/me");
  await page.reload();
  await page.waitForSelector('[data-testid="reading-draft"]');
  expect(await section(page, "EQ1", "certainty").getAttribute("data-by") === "rules"
    && await section(page, "EQ1", "cannot").getAttribute("data-by") === "rules", "and never how sure we are, nor what cannot be concluded");
  expect(await page.locator('[data-testid="accept-text"]').count() === 0, "an analyst does not decide on a text");
  const points = question(page, "EQ1").locator('[data-testid="points"]');
  await points.locator("summary").click();
  const first = points.locator('[data-testid="point"]').first();
  await first.locator('input[type="checkbox"]').first().check();
  await first.locator('input:not([type="checkbox"])').fill("Asked the tax office for the returned letters.");
  await first.locator('input:not([type="checkbox"])').blur();
  await first.locator('input[type="checkbox"]').last().check();
  await page.waitForSelector('[data-question="EQ1"] [data-testid="point"]:first-child[data-saved="true"]');
  await shot(page, "reading-drafts");
  await signOut(page);

  await signIn(page, "reviewer");
  await openQuestions(page);
  await points.locator("summary").click();
  expect(await first.locator('input:not([type="checkbox"])').inputValue() === "Asked the tax office for the returned letters.", "the notes of the evaluator are kept");
  await section(page, "EQ1", "brief").locator('[data-testid="accept-text"]').click();
  await page.waitForSelector('[data-question="EQ1"] [data-section="brief"][data-by="model"]');
  expect((await section(page, "EQ1", "brief").innerText()).includes("accepted by reviewer"), "an accepted text says who wrote it and who accepted it");
  const observed = section(page, "EQ1", "observed");
  await observed.locator('[data-testid="edit-text-button"]').click();
  await observed.locator("textarea").first().fill("The letter raised returns by 40 %.");
  await observed.locator('button[type="submit"]').click();
  await observed.locator('[role="alert"]').waitFor();
  expect(true, "an edited sentence goes through the same checks");
  await observed.locator("textarea").first().fill("The trial did not detect an effect for those who received the letter.");
  await observed.locator('button[type="submit"]').click();
  await page.waitForSelector('[data-question="EQ1"] [data-section="observed"][data-by="model"]');
  await section(page, "EQ1", "next").locator('[data-testid="accept-text"]').click();
  await page.waitForSelector('[data-question="EQ1"] [data-section="next"][data-by="model"]');
  await shot(page, "reading-review");
  await section(page, "EQ1", "next").locator('[data-testid="point-to-recommendation"]').first().click();
  await page.fill('[data-testid="point-recommendation"] input[name="title"]', "Document who received the letter");
  await page.click('[data-testid="point-recommendation"] button[type="submit"]');
  await page.waitForSelector('[data-testid="recommendation"]');
  expect((await page.innerText('[data-testid="recommendation"]')).includes("F-"), "a point becomes a recommendation with its results attached");
  await signOut(page);

  await signIn(page, "decider");
  await openQuestions(page);
  expect((await section(page, "EQ1", "observed").innerText()).includes("for those who received the letter"), "a decision-maker reads the text as it was accepted");
  expect((await question(page, "EQ1").innerText()).includes("Asked the tax office"), "and the point that the evaluators chose to show");
  expect(await question(page, "EQ2").locator('[data-by="model"]').count() === 0, "a draft that nobody accepted is not shown");
  await page.click('[data-testid="lang-fr"]');
  await page.waitForSelector('[data-testid="reading"][lang="fr"]');
  const french = await section(page, "EQ1", "brief").innerText();
  expect(french.includes("Aucun effet n'a été détecté") && french.includes("intervalle à 95 %"), "in French, PoliSight's own sentences until a text is accepted");
  await shot(page, "reading-fr");
  await page.setViewportSize({ width: 390, height: 844 });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1), "the text fits a narrow screen");
  await shot(page, "reading-narrow");

  expect(results.foreign_requests.length === 0, "no request left the application's own origin");
  expect(results.page_errors.length === 0, "no script error in the page");
  await browser.close();
  console.log(JSON.stringify({ ok: true, steps: results.steps.length, foreign_requests: 0, page_errors: 0 }));
})().catch((error) => {
  console.error(String(error && error.stack ? error.stack : error));
  console.error(JSON.stringify({ ok: false, steps: results.steps, page_errors: results.page_errors }));
  process.exit(1);
});
