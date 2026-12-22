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
  await page.goto(`${BASE_URL}/#/`);
  await page.fill('input[name="username"]', "reviewer");
  await page.fill('input[name="password"]', PASSWORD);
  await page.click('button[type="submit"]');
  await page.waitForSelector('[data-testid="who"]');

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
