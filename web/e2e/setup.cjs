// End-to-end test of the assistant of the language model, with PoliSight beside it: consent, download, test, verdict by use,
// a USB key, removal, and what PoliSight offers afterwards. Started by tests/test_e2e.py: WELCOME_URL, ASSISTANT_URL, KEY, SHOTS.
const { chromium } = require("playwright");

const { WELCOME_URL, ASSISTANT_URL, KEY, SHOTS } = process.env;
const own = [WELCOME_URL, ASSISTANT_URL].map((address) => address.split("/#")[0]);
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
  const watch = (page) => {
    page.on("request", (request) => {
      if (!own.some((origin) => request.url().startsWith(origin)) && !request.url().startsWith("data:")) results.foreign_requests.push(request.url());
    });
    page.on("pageerror", (error) => results.page_errors.push(String(error)));
    page.on("dialog", (dialog) => { void dialog.accept(); });
  };
  const app = await context.newPage();
  watch(app);
  await app.goto(WELCOME_URL);
  await app.waitForSelector('[data-testid="welcome"]');
  await app.fill('input[name="username"]', "claire");
  await app.fill('input[name="password"]', "a-long-invented-password");
  await app.fill('input[name="again"]', "a-long-invented-password");
  await app.click('[data-testid="welcome"] button[type="submit"]');
  await app.waitForSelector('[data-testid="who"]');
  await app.click('[data-testid="nav-computer"]');
  await app.waitForSelector('[data-testid="private-model"] button');
  expect((await app.innerText('[data-testid="private-model"]')).includes("Aucun modèle n'est installé"), "PoliSight says that it works without a model");
  await app.click('[data-testid="open-assistant"]');
  await app.waitForSelector('[data-testid="private-model"] .banner');

  const page = await context.newPage();
  watch(page);
  await page.goto(ASSISTANT_URL.replace(/setup\/.*/, "setup/a-wrong-code"));
  await page.waitForSelector('[role="alert"]');
  expect(await page.locator('[data-testid="setup"]').count() === 0, "without its code, the page shows nothing");
  await page.goto("about:blank");
  await page.goto(ASSISTANT_URL);
  await page.waitForSelector('[data-testid="setup"]');
  const first = await page.innerText('[data-testid="setup"]');
  expect(first.includes("Mémoire") && first.includes("Cœurs du processeur"), "it says what this computer is");
  expect(await page.locator('input[name="model"]').count() === 2, "it offers two models");
  await page.check('input[name="model"][value="e2b"]');
  const consent = await page.innerText('[data-testid="step-consent"]');
  expect(consent.includes("registry.ollama.ai") && consent.includes("Apache-2.0") && consent.includes("Rien n'est téléchargé avant"),
    "what will be brought, from where and under which licence is said before the button");
  await shot(page, "setup-consent-fr");
  await page.click('[data-testid="download-now"]');
  await page.waitForSelector('[data-testid="working"] progress');
  await page.waitForFunction(() => Number(document.querySelector('[data-testid="working"] progress')?.value) > 20);
  await shot(page, "setup-download-fr");
  await page.click('[data-testid="stop-work"]');
  await page.waitForSelector('[data-testid="work-stopped"]');
  expect(await page.locator('[data-testid="step-verdict"]').count() === 0, "a stopped download installs nothing");
  await page.click('[data-testid="download-now"]');
  await page.waitForSelector('[data-testid="run-test"]');
  expect((await page.innerText('[data-testid="step-verdict"]')).includes("n'a pas encore été testé"), "it goes on to the end, and the model waits for its test");
  await page.click('[data-testid="run-test"]');
  await page.waitForSelector('[data-testid="verdicts"]', { timeout: 60000 });
  const verdict = (use) => page.getAttribute(`[data-testid="verdicts"] [data-use="${use}"]`, "data-verdict");
  expect(await verdict("texts") === "close" && await verdict("documents") === "not", "the verdict is given by use");
  await page.click('[data-testid="lang-en"]');
  await page.click('[data-testid="step-verdict"] summary');
  await shot(page, "setup-verdict");
  expect((await page.innerText('[data-testid="verdicts"]')).includes("wording only: read closely"), "in words, in English too");

  await page.click('[data-testid="prepare"] summary');
  await page.fill('input[name="prepared"]', KEY);
  await page.click('[data-testid="prepare"] button[type="submit"]');
  await page.waitForSelector('[data-testid="working"]');
  await page.waitForSelector('[data-testid="working"]', { state: "detached", timeout: 60000 });
  expect(await page.locator('[role="alert"]').count() === 0, "a folder for another computer is written");
  await page.click('[data-testid="remove-model"]');
  await page.waitForSelector('[data-testid="step-verdict"]', { state: "detached" });
  await page.waitForSelector('[data-testid="download-now"]:not([disabled])');
  await page.click('[data-testid="have-key"]');
  await page.fill('input[name="folder"]', KEY);
  await page.click('[data-testid="install-from"]');
  await page.waitForSelector('[data-testid="run-test"]', { timeout: 60000 });
  expect(true, "the model is deleted, then installed again from the key");
  await page.click('[data-testid="run-test"]');
  await page.waitForSelector('[data-testid="verdicts"]', { timeout: 60000 });
  await page.click('[data-testid="close-assistant"]');
  await page.waitForSelector('[data-testid="assistant-closed"]');

  await app.click('[data-testid="lang-en"]');
  let said = "";
  for (let i = 0; i < 40 && !said.includes("PoliSight uses it"); i += 1) {
    await app.waitForTimeout(500);
    await app.locator('[data-testid="private-model"] .actions button').last().click();
    await app.waitForSelector('[data-testid="private-model"] p');
    said = await app.innerText('[data-testid="private-model"]');
  }
  expect(said.includes("Gemma 4 E2B") && said.includes("PoliSight uses it"), "PoliSight uses the model once the assistant is closed");
  await shot(app, "setup-computer");
  const offered = await app.evaluate(async () => [(await (await fetch("/api/me")).json()).llm_configured, (await (await fetch("/api/vocabulary")).json()).llm]);
  expect(offered[0] === true && offered[1] === false, "for the use that its test allowed, and not for the others");
  await app.click('[data-testid="stop-polisight"]');
  await app.waitForSelector('[data-testid="stopped"]');

  expect(results.foreign_requests.length === 0, "no request left the two programs");
  expect(results.page_errors.length === 0, "no script error in the pages");
  await browser.close();
  console.log(JSON.stringify({ ok: true, steps: results.steps.length, foreign_requests: 0, page_errors: 0 }));
})().catch((error) => {
  console.error(String(error && error.stack ? error.stack : error));
  console.error(JSON.stringify({ ok: false, steps: results.steps, page_errors: results.page_errors }));
  process.exit(1);
});
