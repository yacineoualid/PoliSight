// End-to-end test of an evaluation planned before its data: two versions compared, the size worked out, the protocol
// sealed then amended, the data added to the same plan, and what changed since. English, then French.
// Started by tests/test_e2e.py: BASE_URL, PASSWORD, SHOTS, DATA_DIR (the file that arrives).
const path = require("node:path");
const { chromium } = require("playwright");

const { BASE_URL, PASSWORD, SHOTS, DATA_DIR } = process.env;
const results = { foreign_requests: [], page_errors: [], steps: [] };

function expect(condition, message) {
  if (!condition) throw new Error(`expectation failed: ${message}`);
  results.steps.push(message);
}
async function shot(page, name) {
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/${name}.png`, fullPage: true });
}
const at = (page, id) => page.locator(`[data-testid="${id}"]`);
const step = async (page, name) => { await page.click(`[data-testid="go-${name}"]`); await page.waitForSelector(`[data-testid="builder"][data-step="${name}"]`); };

async function signIn(page, name) {
  await page.goto(`${BASE_URL}/#/`);
  await page.fill('input[name="username"]', name);
  await page.fill('input[name="password"]', PASSWORD);
  await page.click('button[type="submit"]');
  await page.waitForSelector('[data-testid="who"]');
}

async function figure(page, name, value, source, to = "") {
  await page.fill(`input[name="${name}-from"]`, value);
  if (to) await page.fill(`input[name="${name}-to"]`, to);
  await page.fill(`input[name="${name}-source"]`, source);
}
const workOut = async (page) => { await at(page, "work-out").click(); await page.waitForFunction(() => !document.querySelector('[data-testid="work-out"]').classList.contains("primary")); };

async function plan(page) {
  await page.click('[data-testid="new-study-button"]');
  await page.fill('[data-testid="guided-study"] input[name="title"]', "Reminder letter, next year");
  await at(page, "plan-first").check();
  await page.click('[data-testid="guided-study"] button[type="submit"]');
  await page.waitForSelector('[data-testid="step-policy"]');
  expect(await at(page, "go-files").count() === 0 && await page.locator('select[name="mechanism"]').count() === 0, "a planned study asks for no file");
  await page.fill('input[name="policy-title"]', "Reminder letter before the deadline");
  await page.selectOption('select[name="kind"]', "information");
  await page.fill('input[name="start"]', "2099-01-01");

  await step(page, "expected");
  await page.fill('input[name="version-name"]', "Everybody at once");
  await page.selectOption('select[name="version-mechanism"]', "universal");
  await at(page, "add-file").click();
  const file = at(page, "expected-file");
  await file.locator('input[name="file-description"]').fill("Register of the tax office");
  await file.locator('input[name="file-id"]').fill("trial");
  await file.locator('input[name="holder"]').fill("Tax office");
  await file.locator('input[name="inside"]').fill("400");
  for (const [index, name, role] of [[0, "on_time", "outcome"], [1, "drawn_for_the_letter_1_0", "treatment"], [2, "years_registered", "covariate"]]) {
    await file.locator("text=Add something to record").click();
    const row = file.locator('[data-testid="records"] .row').nth(index);
    await row.locator("input").first().fill(name);
    await row.locator("select").first().selectOption(role);
  }
  await at(page, "add-version").click();
  await page.fill('input[name="version-name"]', "Drawn by lot");
  await page.selectOption('select[name="version-mechanism"]', "randomised");
  await at(page, "expected-file").locator('input[name="outside"]').fill("400");
  await shot(page, "planning-expected");

  await step(page, "questions");
  await page.click("text=Add an indicator");
  await at(page, "indicators").getByLabel("in words").fill("Declared on time");
  await page.click("text=Add a question");
  await at(page, "questions").getByLabel("Evaluation question", { exact: true }).fill("Does the letter raise declarations on time?");

  await step(page, "designs");
  const question = at(page, "planned-EQ1");
  await question.waitFor();
  expect((await question.innerText()).includes("no design can answer"), "with everybody at once, nothing can answer");
  await question.locator("summary").click();
  expect((await question.innerText()).includes("Still possible: the policy has not started"), "and a draw by lot is still possible");
  await at(page, "version-V2").click();
  await page.selectOption('select[name="design-EQ1"]', "impact.experiment");
  await page.waitForSelector('[data-testid="no-figure"]');
  expect((await at(page, "no-figure").innerText()).includes("Say what share is expected"), "no figure without what it rests on");
  await page.fill('input[name="level-from"]', "62");
  expect((await at(page, "figure-level").innerText()).includes("without a source, it is not used"), "a figure without a source does not count");
  await figure(page, "level", "62", "annual report");
  await figure(page, "matters", "5", "head of the office");
  await workOut(page);
  await page.waitForSelector('[data-testid="smallest"]');
  const text = await question.innerText();
  expect(/9\.6 points/.test(text) && text.includes("too small for the effect that matters") && text.includes("To detect the effect that matters"), "the smallest effect, and the size needed");
  await shot(page, "planning-designs");
}

async function seal(page) {
  await step(page, "protocol");
  await page.waitForSelector('[data-testid="open-points"]');
  expect(await at(page, "seal").isDisabled(), "nothing is sealed before a version is retained");
  await page.selectOption('select[name="retained"]', "V2");
  await page.waitForSelector('[data-testid="to-ask"]');
  expect(/drawn_for_the_letter_1_0[^\n]*EQ1/.test(await at(page, "to-ask").innerText()), "the data to ask for say what fails without them");
  await page.fill('textarea[name="protection"]', "Files stay at the tax office.");
  await at(page, "read-protocol").click();
  await page.waitForFunction(() => !document.querySelector('[data-testid="open-points"]').innerText.includes("protection"));
  await at(page, "seal").click();
  await page.waitForSelector('[data-testid="seal-1"]');
  expect(await at(page, "seal").isDisabled(), "sealed, and nothing has changed since");
  const [document_] = await Promise.all([page.waitForEvent("download"), at(page, "get-1-fr-docx").click()]);
  expect(document_.suggestedFilename() === "protocol_fr.docx", "the protocol is a Word document, in French too");
  await shot(page, "planning-protocol");

  await step(page, "expected");
  await at(page, "version-V2").click();
  await at(page, "expected-file").locator('input[name="inside"]').fill("600");
  await at(page, "expected-file").locator('input[name="outside"]').fill("600");
  await step(page, "protocol");
  await page.waitForSelector('input[name="seal-reason"]');
  expect(await at(page, "seal").isDisabled(), "an amendment needs its reason");
  await page.fill('input[name="seal-reason"]', "More offices take part");
  await at(page, "seal").click();
  await page.waitForSelector('[data-testid="seal-2"]');
  expect((await at(page, "seal-2").innerText()).includes("More offices take part") && await at(page, "seal-1").count() === 1, "both seals are kept");
}

async function arrive(page) {
  await at(page, "data-arrived").click();
  await step(page, "policy");
  expect(await page.inputValue('select[name="mechanism"]') === "randomised", "the policy is assigned as the version retained says");
  await step(page, "files");
  await page.setInputFiles('[data-testid="send-files"]', path.join(DATA_DIR, "trial.csv"));
  await page.locator('[data-testid="file"][data-name="trial.csv"] [data-testid="shape"]').selectOption("register");
  await step(page, "columns");
  const card = page.locator('[data-table="trial"]');
  await card.locator('[data-testid="read-columns"]').click();
  await card.locator('[data-testid="column"]').first().waitFor();
  const row = (header) => card.locator(`[data-testid="column"][data-header="${header}"]`);
  await row("Filed on time (1/0)").locator("td:nth-child(5) input").fill("on_time");
  await row("Filed on time (1/0)").locator("td:nth-child(6) select").selectOption("outcome");
  await row("Drawn for the letter (1/0)").locator("td:nth-child(6) select").selectOption("treatment");
  await row("Years registered").locator("td:nth-child(6) select").selectOption("covariate");
  await row("Letter delivered (1/0)").locator("td:nth-child(1) input").uncheck();
  await row("Days after the deadline").locator("td:nth-child(7) select").selectOption("after");
  await at(page, "all-before").click();
  await step(page, "check");
  await at(page, "check-draft").click();
  await page.waitForSelector('[data-testid="check-result"], [data-testid="check-error"]', { timeout: 60000 });
  if (await at(page, "check-error").count()) throw new Error(`the check says: ${await at(page, "check-error").innerText()}`);
  await at(page, "create-study").click();
  await page.waitForSelector('[data-testid="study-1"]');
  await page.click('[data-testid="study-1"] [data-testid="start-run"]');
  await page.waitForSelector('[data-testid="run-1"] a', { timeout: 120000 });

  await page.click('[data-testid="lang-fr"]');
  await page.goto(`${BASE_URL}/#/runs/1/plan`);
  await page.waitForSelector('[data-testid="since-protocol"]');
  await page.waitForSelector('[data-testid="plan-entry"]');
  expect(await page.locator('[data-testid="plan-entry"] select[name="method"]').inputValue() === "impact.experiment", "the analysis plan starts from the protocol");
  const said = await at(page, "since-protocol").innerText();
  expect(said.includes("Depuis le protocole") && said.includes("More offices take part") && /unités dans la politique\s+600\s+\d{3}/.test(said), "expected and found, in French");
  await shot(page, "fr-planning-since");
}

async function main() {
  const browser = await chromium.launch();
  const page = await (await browser.newContext({ locale: "en-GB", viewport: { width: 1280, height: 900 }, acceptDownloads: true })).newPage();
  page.setDefaultTimeout(Number(process.env.STEP_TIMEOUT ?? 20000));
  page.on("pageerror", (e) => results.page_errors.push(String(e)));
  page.on("request", (r) => {
    if (!r.url().startsWith(BASE_URL) && !r.url().startsWith("data:")) results.foreign_requests.push(r.url());
  });
  await signIn(page, "analyst");
  try {
    await plan(page);
    await seal(page);
    await arrive(page);
  } catch (caught) { await shot(page, "failed"); throw caught; }
  await browser.close();
  console.log(JSON.stringify({ ok: true, steps: results.steps.length, foreign_requests: results.foreign_requests.length, page_errors: results.page_errors.length }));
}

main().catch((error) => { console.error(error, results); process.exit(1); });
