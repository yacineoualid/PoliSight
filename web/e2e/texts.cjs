// End-to-end test of findings that rest on texts: a reviewer compares a statement with the words of the
// document, reads the agreement of a theme, and cannot accept one that is not credible.
// Started by tests/test_e2e.py, which prepares both runs: BASE_URL, PASSWORD, SHOTS.
const { chromium } = require("playwright");

const { BASE_URL, PASSWORD, SHOTS } = process.env;
const results = { foreign_requests: [], page_errors: [], steps: [] };

function expect(condition, message) {
  if (!condition) throw new Error(`expectation failed: ${message}`);
  results.steps.push(message);
}

async function shot(page, name) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true });
}

async function signIn(page, name) {
  await page.goto(`${BASE_URL}/#/`);
  await page.fill('input[name="username"]', name);
  await page.fill('input[name="password"]', PASSWORD);
  await page.click('button[type="submit"]');
  await page.waitForSelector('[data-testid="who"]');
}

async function findings(page, run) {
  await page.goto(`${BASE_URL}/#/`);
  await page.click(`[data-testid="run-${run}"] a`);
  await page.click('[data-testid="tab-findings"]');
  await page.waitForSelector(".finding");
}

async function main() {
  const browser = await chromium.launch();
  const page = await (await browser.newContext({ locale: "en-GB", viewport: { width: 1280, height: 900 } })).newPage();
  page.on("pageerror", (e) => results.page_errors.push(String(e)));
  page.on("request", (r) => {
    if (!r.url().startsWith(BASE_URL) && !r.url().startsWith("data:")) results.foreign_requests.push(r.url());
  });
  await signIn(page, "reviewer");

  await findings(page, 1);
  const quoted = page.locator('.finding:has([data-testid="document"])').first();
  expect((await quoted.locator("blockquote").innerText()).includes("carried out by the road authority"),
    "the words of the document are shown");
  const place = await quoted.locator("figcaption").innerText();
  expect(place.includes("Decree 2021-14") && place.includes("Article 3"), "with the document and the article");
  expect((await quoted.innerText()).includes("for you to judge"), "the reviewer is told what was not checked");
  await shot(page, "document-finding");
  await quoted.locator('[data-testid="accept"]').click();
  await page.waitForSelector('.finding[data-status="validated"]');
  expect(true, "a statement of a document is accepted");

  await findings(page, 2);
  const theme = page.locator('.finding:has([data-code="waiting_time"])');
  expect((await theme.locator('[data-testid="agreement"]').innerText()).includes("did not see the model's codes"),
    "a theme says who coded the sample");
  expect(await theme.locator('[data-testid="theme"] table').first().locator("tbody tr").count() === 3,
    "a theme is shown for everyone and by group of respondents");
  expect((await theme.innerText()).includes("not a share of the population"), "and says that it counts contributions");
  await theme.scrollIntoViewIfNeeded();
  const broken = page.locator('.finding:has([data-code="attendance"])');
  expect(await broken.locator('[data-testid="not-credible"]').count() === 1, "a theme that is not credible says so");
  expect(await broken.locator('[data-testid="accept"]').count() === 0, "and cannot be accepted");
  const rare = page.locator('.finding:has([data-code="information"])');
  expect((await rare.locator('[data-testid="agreement"]').innerText()).includes("not assessed")
    && await rare.locator('[data-testid="accept"]').isDisabled(), "a theme that was not assessed cannot be accepted");
  await shot(page, "themes");
  await page.click('[data-testid="lang-fr"]');
  await page.waitForFunction(() => document.body.innerText.includes("Contributions qui évoquent ce thème"));
  expect((await theme.innerText()).includes("Files d'attente"), "a theme is read in French");
  await shot(page, "fr-themes");

  // The study by evaluation question, and a recommendation followed up by the reviewer and a decision-maker.
  await page.click('[data-testid="lang-en"]');
  await findings(page, 1);
  await page.click('[data-testid="sign-off"]');
  await page.waitForFunction(() => !document.querySelector('[data-testid="sign-off"]'));
  await page.click('[data-testid="tab-questions"]');
  await page.waitForSelector('[data-question="EQ1"][data-state="answered"]');
  const blocked = page.locator('[data-question="EQ3"]');
  expect(await blocked.getAttribute("data-state") === "unanswerable", "a question without a possible answer says so");
  await blocked.locator('[data-testid="handled"] summary').click();
  expect((await blocked.innerText()).includes("What would allow it"), "and what would allow one");
  await page.click('[data-testid="tab-policy"]');
  await page.waitForSelector('[data-testid="theory"] svg');
  expect(await page.locator('[data-testid="theory"] svg rect').count() === 5
    && await page.locator('[data-testid="theory"] svg path.link').count() === 4, "the theory of change is drawn");
  await shot(page, "policy");

  // An accepted result is placed on a link by an analyst, and decided on by a reviewer.
  const link = page.locator('[data-testid="theory-link"][data-link="A1>P1"]');
  const toTheory = async () => { await page.click('[data-testid="run-1"] a'); await page.click('[data-testid="tab-policy"]'); await link.waitFor(); };
  expect(await link.getAttribute("data-state") === "unexamined" && await page.locator('[data-testid="place"]').count() === 0, "nobody has examined the link, and a reviewer places nothing");
  await page.click('[data-testid="sign-out"]');
  await signIn(page, "analyst");
  await toTheory();
  await link.locator('[data-testid="place"]').click();
  const form = link.locator('[data-testid="place-form"]');
  await form.locator('select[name="finding"]').selectOption({ index: 1 });
  await form.locator('select[name="says"]').selectOption("supports");
  await form.locator('textarea[name="why"]').fill("The controls led to fewer vehicles");
  await form.locator('button[type="submit"]').click();
  await page.waitForSelector('[data-testid="theory-error"]');
  expect((await page.innerText('[data-testid="theory-error"]')).includes("states an effect"), "a document is not given the words of an effect");
  await form.locator('textarea[name="why"]').fill("The decree names the authority that carries out the controls");
  await form.locator('button[type="submit"]').click();
  await link.locator('[data-testid="evidence"][data-state="waiting"]').waitFor();
  expect(await link.getAttribute("data-state") === "unexamined", "evidence that waits changes nothing");
  await page.click('[data-testid="sign-out"]');
  await signIn(page, "reviewer");
  await toTheory();
  await link.locator('[data-testid="accept-evidence"]').click();
  await page.waitForSelector('[data-testid="theory-link"][data-link="A1>P1"][data-state="supported"]');
  expect(await page.locator('[data-testid="theory-link"]').last().getAttribute("data-link") === "A1>P1", "the links that nobody examined stay first");
  expect((await page.innerText('[data-testid="signs"]')).includes("Documented by accepted evidence"), "the signs of the drawing are explained");
  await page.click('[data-testid="lang-fr"]');
  await page.waitForFunction(() => document.body.innerText.includes("Personne ne l'a examiné"));
  await shot(page, "fr-theory");
  await page.click('[data-testid="lang-en"]');
  await shot(page, "theory");
  await page.click('[data-testid="tab-questions"]');
  const how = page.locator('[data-question="EQ5"][data-state="answered"]');
  await how.waitFor();
  expect((await how.innerText()).includes("It does not measure an effect of the policy") && (await how.innerText()).includes("Fragile"), "the question on how it works is answered, within its limits");
  await how.scrollIntoViewIfNeeded();
  await shot(page, "theory-question");
  await page.click('[data-testid="tab-insights"]');
  await page.click('[data-testid="write-recommendation"]');
  await page.fill('[data-testid="new-recommendation"] input[name="title"]', "Publish the results of the controls");
  await page.fill('[data-testid="new-recommendation"] textarea', "The road authority publishes the number of controls each year.");
  await page.click('[data-testid="new-recommendation"] input[type="checkbox"]');
  await page.click('[data-testid="new-recommendation"] button[type="submit"]');
  await page.waitForSelector('[data-testid="recommendation"][data-status="proposed"]');
  expect(true, "a reviewer writes a recommendation that rests on an accepted result");
  await page.click('[data-testid="sign-out"]');
  await signIn(page, "decider");
  await page.click('[data-testid="run-1"] a');
  await page.waitForSelector('[data-question="EQ1"] [data-testid="reading"]');
  expect((await page.innerText('[data-question="EQ1"]')).includes("carried out by the road authority"),
    "a decision-maker opens the study on its questions");
  await shot(page, "questions-decider");
  await page.click('[data-testid="nav-recommendations"]');
  const followed = page.locator('[data-testid="recommendation"]');
  await followed.locator("summary").last().click();
  await followed.locator('select[name="status"]').selectOption("accepted");
  await followed.locator('input[name="owner"]').fill("Road authority");
  await followed.locator('input[name="due"]').fill("2020-06-30");
  await followed.locator('[data-testid="change"] button[type="submit"]').click();
  await page.waitForSelector('[data-testid="recommendation"][data-status="accepted"]');
  await followed.locator("summary").first().click();
  const history = await followed.locator('[data-testid="history"]').innerText();
  expect(history.includes("reviewer") && history.includes("decider") && history.includes("Road authority"),
    "every change is shown with its author");
  expect((await followed.innerText()).includes("Overdue"), "a recommendation past its date is marked");
  await page.click('[data-testid="lang-fr"]');
  await page.waitForFunction(() => document.body.innerText.includes("En retard"));
  await shot(page, "fr-recommendations");

  expect(results.foreign_requests.length === 0, "no request left the application's own origin");
  expect(results.page_errors.length === 0, "no script error in the page");
  await browser.close();
}

main().then(() => {
  console.log(JSON.stringify({ ok: true, steps: results.steps.length, foreign_requests: 0, page_errors: 0 }));
}).catch((error) => {
  console.error(error.stack || String(error));
  console.error(JSON.stringify({ ok: false, ...results }));
  process.exit(1);
});
