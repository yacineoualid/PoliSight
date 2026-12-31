// End-to-end test of a review from another computer: two installations exchange a file and an answer.
// Started by tests/test_e2e.py: ADA_URL (the analyst), GRACE_URL (the colleague), PASSWORD, FILES, SHOTS.
// EXCHANGE_PICTURE: where to write the picture of the README (docs/images/exchange.png).
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const { ADA_URL, GRACE_URL, PASSWORD, FILES, SHOTS } = process.env;
const results = { foreign_requests: [], page_errors: [], steps: [] };

function expect(condition, message) {
  if (!condition) throw new Error(`expectation failed: ${message}`);
  results.steps.push(message);
}

async function shot(page, name) {
  if (!SHOTS) return;
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true });
}

async function desk(browser, base, person) {
  const page = await (await browser.newContext({ locale: "en-GB", viewport: { width: 1280, height: 860 }, acceptDownloads: true, deviceScaleFactor: process.env.EXCHANGE_PICTURE ? 2 : 1 })).newPage();
  page.setDefaultTimeout(Number(process.env.STEP_TIMEOUT) || 20000);
  page.on("request", (request) => { if (!request.url().startsWith(base) && !/^(data|blob):/.test(request.url())) results.foreign_requests.push(request.url()); });
  page.on("pageerror", (error) => results.page_errors.push(String(error)));
  await page.goto(base);
  await page.fill('input[name="username"]', person);
  await page.fill('input[name="password"]', PASSWORD);
  await page.click('button[type="submit"]');
  await page.waitForSelector('[data-testid="who"]');
  await page.click('[data-testid="lang-en"]');
  return page;
}

async function save(page, click, name) {
  const [download] = await Promise.all([page.waitForEvent("download"), click()]);
  const target = path.join(FILES, name);
  await download.saveAs(target);
  return target;
}

async function main() {
  const browser = await chromium.launch();
  const ada = await desk(browser, ADA_URL, "ada"), grace = await desk(browser, GRACE_URL, "grace");

  // The analyst writes a file, and is told what it holds.
  await ada.goto(`${ADA_URL}/#/runs/1/exchange`);
  await ada.waitForSelector('[data-testid="ask-review"]');
  expect(await ada.locator('[data-testid="same-person"]').count() === 1, "the study says that one person did both");
  const holds = await ada.innerText('[data-testid="ask-review"]');
  expect(holds.includes("What stays here") && holds.includes("the names of your files and of their columns"), "the page says what the file holds and what it does not");
  await ada.click('[data-testid="write-file"]');
  await ada.waitForSelector('[data-testid="sent-file"]');
  expect((await ada.innerText('[data-testid="ask-review"]')).includes("PoliSight sends nothing"), "PoliSight says that it sends nothing");
  await shot(ada, "exchange-ask");
  const file = await save(ada, () => ada.click('[data-testid="request-link"]'), "request.zip");

  // The colleague opens it: another file is refused, this one opens as a received study.
  await grace.click('[data-testid="open-review"] summary');
  const broken = path.join(FILES, "broken.zip");
  fs.writeFileSync(broken, fs.readFileSync(file).subarray(0, 900));
  await grace.setInputFiles('[data-testid="review-file"]', broken);
  await grace.waitForSelector('[data-testid="open-review"] [role="alert"]');
  expect((await grace.innerText('[data-testid="open-review"] [role="alert"]')).includes("not a review file"), "a damaged file is refused");
  await grace.setInputFiles('[data-testid="review-file"]', file);
  await grace.waitForSelector('[data-testid="reply"]');
  const code = await grace.innerText('[data-testid="my-code"] [data-testid="code"]');
  const tabs = await grace.locator('[data-testid="menu"] a').allInnerTexts();
  expect(!tabs.some((name) => /Quality|Documents|Compare|Reports|Insights/.test(name)), "a received study offers results and nothing to run");
  expect(await grace.locator('[data-testid="write-answer"]').isDisabled(), "there is no answer before a decision");
  for (const name of await grace.locator('[data-testid="menu"] a').evaluateAll((all) => all.map((a) => a.dataset.testid))) {
    await grace.click(`[data-testid="${name}"]`);
    await grace.waitForLoadState("networkidle");
    await grace.waitForTimeout(150);
    const wrong = await grace.locator('main [role="alert"], main .error').allInnerTexts();
    if (wrong.length > 0) throw new Error(`${name}: ${wrong.join(" | ")}`);
    await shot(grace, `received-${name}`);
  }
  expect(true, "each page of a received study opens without an error");
  await grace.click('[data-testid="tab-exchange"]');
  await grace.click('[data-testid="reply"] a[href$="/findings"]');
  await grace.waitForSelector(".finding");
  const cards = grace.locator('.finding:has([data-testid="accept"])'), count = await cards.count();
  for (let i = 0; i < count; i += 1) {
    const card = cards.nth(i);
    if (!(await card.locator('[data-testid="accept"]').isVisible())) await card.locator("details:has([data-testid=accept]) > summary").first().click();
    for (const select of await card.locator('[data-testid="checklist"] select').all()) await select.selectOption("yes");
    await Promise.all([grace.waitForResponse((r) => r.url().includes("/review")), card.locator('[data-testid="accept"]').click()]);
    await grace.waitForLoadState("networkidle");
  }
  await grace.click('[data-testid="sign-off"]');
  await grace.waitForFunction(() => !document.querySelector('[data-testid="sign-off"]'));
  expect(count > 0, "the colleague decides with the same pages and signs off");
  await grace.click('[data-testid="tab-exchange"]');
  await grace.click('[data-testid="lang-fr"]');
  await grace.waitForFunction(() => document.body.innerText.includes("Votre réponse"));
  await grace.fill('input[name="reviewer"]', "Claire Dupont");
  await shot(grace, "fr-exchange-reply");
  const answer = await save(grace, () => grace.click('[data-testid="write-answer"]'), "answer.json");

  // The analyst compares the code, reads who decided what, and records it.
  const changed = path.join(FILES, "changed.json");
  fs.writeFileSync(changed, fs.readFileSync(answer, "utf8").replace("Claire Dupont", "Somebody Else"));
  await ada.setInputFiles('[data-testid="answer-file"]', changed);
  await ada.waitForSelector('[data-testid="answer-error"]');
  expect((await ada.innerText('[data-testid="answer-error"]')).includes("signature"), "an answer that was changed is refused");
  await ada.setInputFiles('[data-testid="answer-file"]', answer);
  await ada.waitForSelector('[data-testid="answer-shown"]');
  expect(await ada.innerText('[data-testid="compare-code"] [data-testid="code"]') === code, "both screens show the same code");
  expect(await ada.locator('[data-testid="answer-decision"]').count() === count, "each decision is shown before it is recorded");
  await shot(ada, "exchange-answer");
  if (process.env.EXCHANGE_PICTURE) {
    await ada.evaluate(() => window.scrollTo(0, document.querySelector('[data-testid="receive-answer"]').getBoundingClientRect().top + window.scrollY - 72));
    await ada.waitForTimeout(200);
    await ada.screenshot({ path: process.env.EXCHANGE_PICTURE });
  }
  await ada.click('[data-testid="record-answer"]');
  await ada.waitForSelector('[data-testid="answer-recorded"]');
  await ada.waitForFunction(() => !document.querySelector('[data-testid="same-person"]'));
  expect((await ada.innerText('[data-testid="elsewhere"]')).includes("Claire Dupont, from another computer"), "the study says who reviewed, and that the mention of one person is gone");
  await ada.click('[data-testid="lang-fr"]');
  await ada.waitForFunction(() => document.body.innerText.includes("depuis un autre ordinateur"));
  await shot(ada, "fr-exchange-done");

  expect(results.foreign_requests.length === 0, "no request left the two installations");
  expect(results.page_errors.length === 0, "no script error in the page");
  await browser.close();
}

main().then(() => {
  console.log(JSON.stringify({ ok: true, steps: results.steps.length }));
}).catch((error) => {
  console.error(error.stack || String(error));
  console.error(JSON.stringify({ ok: false, ...results }));
  process.exit(1);
});
