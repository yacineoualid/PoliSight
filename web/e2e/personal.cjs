// End-to-end test of PoliSight on one computer: first start, demonstration, both roles, the mention, stop.
// Started by tests/test_e2e.py on the real program: WELCOME_URL (the address that its window shows), SHOTS.
const { chromium } = require("playwright");

const { WELCOME_URL, SHOTS } = process.env;
const BASE_URL = WELCOME_URL.split("/#")[0];
const results = { foreign_requests: [], page_errors: [], steps: [] };

function expect(condition, message) {
  if (!condition) throw new Error(`expectation failed: ${message}`);
  results.steps.push(message);
}

async function shot(page, name) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true });
}

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ locale: "fr-FR", viewport: { width: 1280, height: 900 } });
  const page = await context.newPage();
  page.on("request", (request) => {
    if (!request.url().startsWith(BASE_URL) && !request.url().startsWith("data:")) results.foreign_requests.push(request.url());
  });
  page.on("pageerror", (error) => results.page_errors.push(String(error)));
  page.on("dialog", (dialog) => { void dialog.accept(); });

  await page.goto(WELCOME_URL);
  await page.waitForSelector('[data-testid="welcome"]');
  const welcome = await page.innerText('[data-testid="welcome"]');
  expect(welcome.includes("Analyse et relecture par la même personne") && welcome.includes("BitLocker"),
    "the first start says what working alone means, and what protects the disk");
  await shot(page, "personal-welcome-fr");
  await page.fill('input[name="username"]', "claire");
  await page.fill('input[name="password"]', "a-long-invented-password");
  await page.fill('input[name="again"]', "another-long-password");
  await page.click('[data-testid="welcome"] button[type="submit"]');
  await page.waitForSelector('[role="alert"]');
  expect(true, "two different passwords are refused");
  await page.fill('input[name="again"]', "a-long-invented-password");
  await page.click('[data-testid="welcome"] button[type="submit"]');
  await page.waitForSelector('[data-testid="who"]');
  expect((await page.innerText('[data-testid="who"]')).includes("Évaluateur"), "the account is created and signed in");

  await page.click('[data-testid="lang-en"]');
  await page.waitForSelector('[data-testid="add-demonstration"]:not([disabled])');
  const options = await page.locator('[data-testid="demonstration"] option').evaluateAll((all) => all.map((o) => o.value));
  await page.selectOption('[data-testid="demonstration"] select', options.find((name) => name.includes("letter")));
  await shot(page, "personal-empty");
  await page.click('[data-testid="add-demonstration"]');
  await page.waitForSelector('[data-testid="run-1"] a', { timeout: 300000 });
  expect(true, "a demonstration is added and run from an empty list");
  await page.click('[data-testid="run-1"] a');
  // What comes next is said on every page, and each step leads to the following one.
  const step = (name) => page.waitForSelector(`[data-testid="next-step"][data-step="${name}"]`, { timeout: 120000 });
  const follow = async (name) => { await step(name); await page.click('[data-testid="next-step"] a'); };
  await step("lock_plan");
  await page.waitForSelector('[data-testid="questions-card"] li');
  expect(await page.locator('[data-testid="path"] [data-step="plan"][data-state="here"]').count() === 1, "the overview shows where the study stands");
  await shot(page, "personal-overview");
  const wanted = page.locator('[data-testid="menu"] a');
  for (const [width, height] of [[1366, 768], [1024, 700]]) {
    await page.setViewportSize({ width, height });
    const cut = await wanted.evaluateAll((all) => all.filter((a) => {
      const box = a.getBoundingClientRect(), side = a.closest(".side").getBoundingClientRect();
      return box.left < 0 || box.right > side.right + 1 || a.scrollWidth > a.clientWidth + 1;
    }).map((a) => a.textContent));
    expect(cut.length === 0 && await wanted.count() >= 12, `every page of the menu is whole at ${width} pixels ${cut.join(", ")}`);
  }
  await page.setViewportSize({ width: 390, height: 800 });
  await page.waitForFunction(() => !document.querySelector(".menu").open);
  expect(!(await wanted.first().isVisible()), "on a narrow screen the menu is folded");
  await page.click(".menu > summary");
  await page.click('[data-testid="tab-policy"]');
  await page.waitForFunction(() => !document.querySelector(".menu").open);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), "a narrow screen does not scroll sideways");
  await page.setViewportSize({ width: 1280, height: 900 });
  await follow("lock_plan");
  await page.click('[data-testid="lock-plan"]');
  await page.waitForSelector('[data-testid="plan-card"][data-locked="true"]', { timeout: 120000 });
  await follow("decide");
  await page.waitForSelector('[data-testid="effect"]');
  expect(await page.locator('[data-testid="same-person"]').count() === 0, "nothing is said before a result is accepted");
  const checklist = page.locator('.finding:has([data-testid="effect"])').first();
  for (const select of await checklist.locator('[data-testid="checklist"] select').all()) await select.selectOption("yes");
  await checklist.locator('[data-testid="accept"]').click();
  await page.waitForSelector('.finding[data-status="validated"]');
  expect(true, "the same account locks the plan and accepts the effect");
  await page.waitForSelector('[data-testid="same-person"]');
  expect((await page.innerText('[data-testid="same-person"]')).includes("same person: claire"), "the study says that one person did both");
  while (await page.locator('.finding[data-status="candidate"]').count() > 0) {
    const next = page.locator('.finding[data-status="candidate"]').first();
    const name = await next.getAttribute("data-testid");
    await next.locator('[data-testid="reject"]').click();
    await page.waitForSelector(`[data-testid="${name}"][data-status="rejected"]`);
  }
  await step("sign_off");
  await page.click('[data-testid="sign-off"]');
  await page.waitForFunction(() => !document.querySelector('[data-testid="sign-off"]'));
  await page.click('[data-testid="tab-questions"]');
  await page.waitForSelector('[data-testid="reading"]');
  await shot(page, "personal-questions");
  await follow("read");
  await page.waitForSelector('[data-testid="pdf-note"]');
  expect(await page.locator('[data-testid="reviewed-reports"] li').count() === 4, "the reports after review are there, with how to make a PDF");
  await shot(page, "personal-reports");

  await page.click('[data-testid="nav-computer"]');
  await page.waitForSelector('[data-testid="computer"]');
  await shot(page, "personal-computer");
  expect(await page.locator('[data-testid="tab-users"], [data-testid="tab-llm"]').count() === 2, "accounts and the language model are under this computer");
  await page.click('[data-testid="stop-polisight"]');
  await page.waitForSelector('[data-testid="stopped"]');
  expect(true, "PoliSight is stopped from the application");

  expect(results.foreign_requests.length === 0, "no request left the application's own origin");
  expect(results.page_errors.length === 0, "no script error in the page");
  await browser.close();
  console.log(JSON.stringify({ ok: true, steps: results.steps.length, foreign_requests: 0, page_errors: 0 }));
})().catch((error) => {
  console.error(String(error && error.stack ? error.stack : error));
  console.error(JSON.stringify({ ok: false, steps: results.steps, page_errors: results.page_errors }));
  process.exit(1);
});
