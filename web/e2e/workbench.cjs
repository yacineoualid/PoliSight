// End-to-end test of the work done without a file of declarations: a study is created from an upload, its
// plan is edited and locked, documents are asked, contributions are coded, unmatched names are decided.
// Started by tests/test_e2e.py: BASE_URL, PASSWORD, STUB_URL, SHOTS, DATA_DIR (the files to send).
const path = require("node:path");
const { chromium } = require("playwright");

const { BASE_URL, PASSWORD, SHOTS, STUB_URL, DATA_DIR } = process.env;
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

async function signOut(page) {
  await page.click('[data-testid="sign-out"]');
  await page.waitForSelector('input[name="username"]');
}

const at = (page, id) => page.locator(`[data-testid="${id}"]`);
const step = async (page, name) => { await page.click(`[data-testid="go-${name}"]`); await page.waitForSelector(`[data-testid="builder"][data-step="${name}"]`); };
const inFrench = (page) => page.click('[data-testid="lang-fr"]');
const openTab = async (page, run, name) => {
  await page.goto(`${BASE_URL}/#/runs/${run}/${name}`);
  await page.waitForSelector(`[data-testid="tab-${name}"][aria-current="page"]`);
};

async function openGuided(page, title) {
  await page.goto(`${BASE_URL}/#/`);
  await page.click('[data-testid="new-study-button"]');
  await page.fill('[data-testid="guided-study"] input[name="title"]', title);
  await page.click('[data-testid="guided-study"] button[type="submit"]');
  await page.waitForSelector('[data-testid="step-policy"]');
}

/** Read the columns of a table and declare those that matter: header, name, role, moment, type. */
async function declare(page, table, columns) {
  const card = page.locator(`[data-table="${table}"]`);
  await card.locator('[data-testid="read-columns"]').click();
  await card.locator('[data-testid="column"]').first().waitFor();
  for (const [header, name, role, when] of columns) {
    const row = card.locator(`[data-testid="column"][data-header="${header}"]`);
    if (name) await row.locator("td:nth-child(5) input").fill(name);
    if (role) await row.locator("td:nth-child(6) select").selectOption(role);
    if (when) await row.locator("td:nth-child(7) select").selectOption(when);
  }
  return card;
}

async function createAndRun(page, number, run = number) {
  await step(page, "check");
  await at(page, "check-draft").click();
  await page.waitForSelector('[data-testid="check-result"], [data-testid="check-error"]', { timeout: 60000 });
  const failed = at(page, "check-error");
  if (await failed.count()) throw new Error(`the check says: ${await failed.innerText()}`);
  await shot(page, `${number}-check`);
  await at(page, "create-study").click();
  await page.waitForSelector(`[data-testid="study-${number}"]`);
  await page.click(`[data-testid="study-${number}"] [data-testid="start-run"]`);
  await page.waitForSelector(`[data-testid="run-${run}"] a`, { timeout: 120000 });
}

/** A randomised trial, from an empty form to an accepted-or-not effect, in English. */
async function trial(page) {
  await openGuided(page, "Reminder letter in my region");
  await page.click("text=Start from a text of the policy");
  await page.fill('[data-testid="policy-text"]', "From 1 January 2021 a reminder letter is sent before the deadline to taxpayers drawn by lot.");
  await at(page, "read-text").click();
  const start = at(page, "proposals").locator("li", { hasText: "Start" });
  await start.waitFor();
  expect((await start.innerText()).includes("1 January 2021"), "a proposal comes with the words that support it");
  expect(await page.inputValue('input[name="start"]') === "", "nothing is filled in before the click");
  await start.locator("button").click();
  expect(await page.inputValue('input[name="start"]') === "2021-01-01", "then the date is");
  await page.fill('input[name="policy-title"]', "Reminder letter before the deadline");
  await page.selectOption('select[name="kind"]', "information");
  await page.selectOption('select[name="mechanism"]', "randomised");
  await shot(page, "builder-policy");

  await step(page, "files");
  await page.setInputFiles('[data-testid="send-files"]', path.join(DATA_DIR, "trial.csv"));
  const file = page.locator('[data-testid="file"][data-name="trial.csv"]');
  await file.locator('[data-testid="shape"]').selectOption("register");
  await file.getByLabel("What is a unit called?").fill("Taxpayer");
  await step(page, "columns");
  const card = await declare(page, "trial", [["Trade", "trade", "equity_dimension"], ["Tax office", "tax_office", "stratum"],
    ["Years registered", "years_registered", "covariate"], ["Filed late last year (1/0)", "late_before", "covariate"],
    ["Filed on time (1/0)", "on_time", "outcome", "after"]]);
  const row = (header) => card.locator(`[data-testid="column"][data-header="${header}"]`);
  expect(await row("Name").locator("td:nth-child(3) input").isChecked(), "a name is flagged before anything is shown");
  await card.locator('[data-testid="show-values"]').click();
  await page.waitForFunction(() => document.querySelector('[data-header="Trade"] small').innerText.includes("("));
  expect(!(await row("Name").innerText()).includes("("), "no value of a column that identifies somebody");
  await card.locator('[data-testid="suggest"]').click();
  await row("Drawn for the letter (1/0)").locator('[data-testid="accept-role"]').click();
  expect(await row("Drawn for the letter (1/0)").locator("td:nth-child(6) select").inputValue() === "treatment", "a role proposed by the model is accepted by a click");
  await row("Letter delivered (1/0)").locator("td:nth-child(1) input").uncheck();
  await row("Days after the deadline").locator("td:nth-child(7) select").selectOption("after");
  expect((await card.innerText()).includes("still to date: 1"), "when a column was recorded is asked, not assumed");
  await at(page, "all-before").click();
  await shot(page, "builder-columns");

  await step(page, "questions");
  await page.click("text=Add an indicator");
  await at(page, "indicators").getByLabel("in words").fill("Declared on time");
  await page.click("text=Add a question");
  await at(page, "questions").getByLabel("Evaluation question", { exact: true }).fill("Does the letter raise declarations on time?");
  await shot(page, "builder-questions");
  await createAndRun(page, 1);
  expect(true, "a study is created and run without a file of declarations");

  await openTab(page, 1, "plan");
  await page.waitForSelector('[data-testid="plan-editor"]');
  await at(page, "add-analysis").click();
  const entry = at(page, "plan-entry");
  await at(page, "check-plan").click();
  await page.waitForSelector('[data-testid="plan-said"].error');
  expect(true, "an incomplete plan is refused in words");
  await entry.locator('select[name="method"]').selectOption("impact.experiment");
  expect((await entry.innerText()).includes("feasible"), "the verdict of the advisor is next to the design");
  await entry.locator("summary").click();
  expect(await entry.getByLabel("years_registered").count() === 1, "a variable with many values is not offered as a group");
  await entry.getByLabel("trade").first().check();
  await entry.getByLabel("years_registered").check();
  await at(page, "check-plan").click();
  await page.waitForSelector('[data-testid="plan-said"].note');
  await shot(page, "plan-editor");
  await at(page, "lock-plan").click();
  await page.waitForSelector('[data-testid="plan-card"][data-locked="true"]', { timeout: 120000 });
  if (await at(page, "plan-stopped").count()) throw new Error(await at(page, "plan-stopped").innerText());
  await openTab(page, 1, "findings");
  await page.waitForSelector('[data-testid="effect"]');
  expect(true, "the locked plan gives an effect");
}

/** Firms and an aid paid to some of them, whose names were typed by hand: in French. */
async function firms(page) {
  await inFrench(page);
  await openGuided(page, "Aide aux entreprises");
  await page.fill('input[name="policy-title"]', "Aide à l'équipement");
  await step(page, "files");
  await page.setInputFiles('[data-testid="send-files"]', [path.join(DATA_DIR, "firms.csv"), path.join(DATA_DIR, "aid.csv")]);
  await page.locator('[data-name="firms.csv"] [data-testid="shape"]').selectOption("register");
  await page.locator('[data-name="aid.csv"] [data-testid="shape"]').selectOption("linked");
  await shot(page, "fr-builder-files");
  await step(page, "columns");
  await declare(page, "firms", [["Company", "company"], ["Size", "size", "covariate"], ["Sector", "sector", "equity_dimension"]]);
  const aid = await declare(page, "aid", [["Holder", "holder"], ["Aid", "aid", "", "policy"]]);
  await aid.getByLabel(/^Colonne de firms/).selectOption("company");
  await aid.getByLabel("Colonne de ce fichier qui l'identifie").selectOption("holder");
  await aid.getByLabel("Les deux sont").selectOption("normalised_name");
  await step(page, "questions");
  await page.click("text=Ajouter une question");
  await at(page, "questions").getByLabel("Question d'évaluation", { exact: true }).fill("Et si l'aide était réservée aux plus petites ?");
  await at(page, "questions").getByLabel("Ce qui est demandé").selectOption("rule_change");
  await page.click("text=Ajouter une condition");
  const rule = page.locator(".rule");
  await rule.getByLabel("Variable").selectOption("size");
  await rule.getByLabel("Comparaison").selectOption("<=");
  await rule.getByLabel("Valeur").fill("4");
  await createAndRun(page, 2);
  await openTab(page, 2, "linkage");
  const names = at(page, "linkage").locator("tbody tr");
  await names.first().waitFor();
  expect(await names.count() === 2, "names that matched nothing wait for a person");
  await names.nth(0).locator("select").selectOption("ATELIERAK");
  await page.waitForFunction(() => document.querySelector('[data-testid="linkage"] tbody select').value === "ATELIERAK");
  await names.nth(1).locator("select").selectOption("");
  await shot(page, "fr-linkage");
  await page.goto(`${BASE_URL}/#/`);
  await page.click('[data-testid="study-2"] [data-testid="start-run"]');
  await page.waitForSelector('[data-testid="run-3"] a', { timeout: 120000 });
  await openTab(page, 3, "linkage");
  await names.first().waitFor();
  expect(await names.nth(0).locator("select").inputValue() === "ATELIERAK" && await names.nth(1).locator("select").inputValue() === "",
    "the next run takes the decisions, and they can still be corrected");
  await openTab(page, 3, "plan");
  await at(page, "add-analysis").click();
  const entry = at(page, "plan-entry");
  await entry.locator('select[name="method"]').selectOption("simulation.rule_change");
  await entry.locator("summary").click();
  await at(page, "add-alternative").click();
  await entry.getByLabel("Nom de cette règle").fill("Taille 2 au plus");
  await entry.getByRole("button", { name: "Ajouter une condition" }).click();
  const other = entry.locator(".rule");
  await other.getByLabel("Variable").selectOption("size");
  await other.getByLabel("Comparaison").selectOption("<=");
  await other.getByLabel("Valeur").fill("2");
  await entry.getByLabel("Taux de recours").selectOption("full");
  await shot(page, "fr-rule-editor");
  await at(page, "check-plan").click();
  await page.waitForSelector('[data-testid="plan-said"]');
  if (await page.locator('[data-testid="plan-said"].error').count()) throw new Error(await at(page, "plan-said").innerText());
  await at(page, "lock-plan").click();
  await page.waitForSelector('[data-testid="plan-card"][data-locked="true"]', { timeout: 60000 });
  if (await at(page, "plan-stopped").count()) throw new Error(await at(page, "plan-stopped").innerText());
  await openTab(page, 3, "findings");
  await page.waitForSelector('[data-testid="simulation"]');
  expect((await page.locator('.finding:has([data-testid="simulation"])').first().innerText()).includes("Taille 2 au plus"), "a rule written on screen is simulated");
}

/** What people wrote, coded by the model and by a person, and a document that is asked. */
async function texts(page) {
  await page.click('[data-testid="lang-en"]');
  await openGuided(page, "What families say");
  await step(page, "files");
  await page.setInputFiles('[data-testid="send-files"]', [path.join(DATA_DIR, "voices.csv"), path.join(DATA_DIR, "circular.html")]);
  await page.locator('[data-name="voices.csv"] [data-testid="shape"]').selectOption("contributions");
  await page.locator('[data-name="circular.html"] input[type="checkbox"]').check();
  await step(page, "columns");
  await declare(page, "voices", [["Number", "number", "contribution_id"], ["Who", "who", "respondent_group"], ["Language", "language", "language"], ["Answer", "answer", "text"]]);
  await step(page, "questions");
  await page.click("text=Add a question");
  await at(page, "questions").getByLabel("Evaluation question", { exact: true }).fill("How do families live the service?");
  await at(page, "questions").getByLabel("What is asked").selectOption("perception_and_experience");
  await createAndRun(page, 3, 4);

  await openTab(page, 4, "voices");
  await at(page, "propose").click();
  await page.waitForFunction(() => Number(document.querySelector('[data-testid="codebook"]').dataset.proposed) > 0, undefined, { timeout: 60000 });
  await at(page, "edit-codebook").click();
  const editor = at(page, "codebook-editor");
  while (await editor.getByRole("button", { name: "Remove" }).count() > 1) await editor.getByRole("button", { name: "Remove" }).last().click();
  await editor.getByLabel("Short name").fill("waiting_time");
  await editor.getByLabel("Label (EN)").fill("Waiting time");
  await editor.getByLabel("Label (FR)").fill("Attente");
  await editor.getByLabel("Definition").fill("The person speaks of queues or of waiting before being served.");
  await editor.getByLabel("Include").fill("Any mention of a queue.");
  await editor.getByLabel("Leave out").fill("Distance to the place.");
  await shot(page, "codebook-editor");
  await at(page, "approve-codebook").click();
  await at(page, "code-all").click();
  await page.waitForSelector("text=contributions coded by", { timeout: 60000 });
  await at(page, "draw-sample").click();
  await at(page, "start-coding").click();
  const hand = at(page, "hand-coding");
  await hand.waitFor();
  const drawn = Number((await hand.locator(".eyebrow").innerText()).split("/")[1]);
  await shot(page, "hand-coding");
  expect(await at(page, "agreement-table").count() === 0 && await at(page, "read-contributions").count() === 0,
    "nothing tells the person what the model gave until the sample is coded");
  for (let done = 0; done < drawn; done += 1) {
    await page.waitForSelector(`[data-testid="hand-coding"][data-done="${done}"]`);
    if (/queue|line|wait/i.test(await hand.locator("blockquote").innerText())) await hand.locator('input[name="waiting_time"]').check();
    await at(page, "next-contribution").click();
  }
  await page.waitForSelector('[data-testid="write-themes"]');
  expect((await at(page, "agreement-table").innerText()).includes("Kappa"), "a person coded the sample on screen, and the agreement is shown");
  await at(page, "write-themes").click();
  await page.waitForSelector('[data-testid="themes-written"]', { timeout: 60000 });
  await at(page, "read-contributions").locator("select").selectOption("waiting_time");
  await at(page, "read-contributions").locator("button").click();
  await page.waitForSelector('[data-testid="read-contributions"] blockquote');
  expect(true, "an analyst reads the contributions under a code");
  await shot(page, "voices");

  await openTab(page, 4, "library");
  await page.waitForSelector('[data-testid="documents"] tbody tr');
  await page.setInputFiles('[data-testid="add-document"]', path.join(DATA_DIR, "guide.txt"));
  await page.waitForFunction(() => document.querySelectorAll('[data-testid="documents"] tbody tr').length === 2);
  await page.fill('[data-testid="ask"] input[name="question"]', "Who prepares the meals?");
  await page.click('[data-testid="ask"] button[type="submit"]');
  await page.waitForSelector('[data-testid="answer"][data-found="true"]', { timeout: 60000 });
  expect((await at(page, "answer").first().locator("blockquote").first().innerText()).includes("municipal kitchen"), "an answer quotes the document");
  await page.fill('[data-testid="ask"] input[name="question"]', "How many jobs were created?");
  await page.click('[data-testid="ask"] button[type="submit"]');
  await page.waitForSelector('[data-testid="answer"][data-found="false"]', { timeout: 60000 });
  expect(true, "a question the documents do not answer gets no answer");
  await at(page, "keep").click();
  await page.waitForSelector("text=Kept: a reviewer decides on it.", { timeout: 60000 });
  await shot(page, "library");
  await inFrench(page);
  await page.waitForSelector("text=Interroger les documents");
  await shot(page, "fr-library");
  await openTab(page, 4, "voices");
  await page.waitForSelector("text=Accord entre les deux");
  await shot(page, "fr-voices");
  await openTab(page, 1, "plan");
  await page.waitForSelector('[data-testid="plan-card"][data-locked="true"]');
  await openTab(page, 3, "advisor");
  expect(true, "the same views in French");
  await page.goto(`${BASE_URL}/#/`);
  await page.click('[data-testid="created"] summary');
  await page.click('[data-testid="created"] a');
  await page.waitForSelector('[data-testid="step-policy"]');
  expect(await page.inputValue('input[name="policy-title"]') === "Reminder letter before the deadline", "what was declared can be opened again");
}

async function main() {
  const browser = await chromium.launch();
  const page = await (await browser.newContext({ locale: "en-GB", viewport: { width: 1280, height: 900 } })).newPage();
  page.setDefaultTimeout(Number(process.env.STEP_TIMEOUT ?? 20000));
  page.on("pageerror", (e) => results.page_errors.push(String(e)));
  page.on("request", (r) => {
    if (!r.url().startsWith(BASE_URL) && !r.url().startsWith("data:")) results.foreign_requests.push(r.url());
  });
  await signIn(page, "admin");
  await page.click('[data-testid="tab-llm"]');
  await page.fill('input[name="base_url"]', STUB_URL);
  await page.fill('input[name="model"]', "stub");
  await page.fill('input[name="embedding_model"]', "stub-embedding");
  await page.click('[data-testid="llm-save"]');
  await page.waitForFunction(() => document.querySelector('[data-testid="llm-current"]').innerText.includes("stub-embedding"));
  await at(page, "llm-check").click();
  await page.waitForSelector('[data-testid="llm-checked"]', { timeout: 60000 });
  expect((await at(page, "llm-checked").innerText()).includes("request of real size"), "the model server is checked with a request of real size");
  await signOut(page);
  await signIn(page, "analyst");
  try {
    await trial(page);
    await firms(page);
    await texts(page);
  } catch (caught) { await shot(page, "failed"); throw caught; }
  await signOut(page);

  await signIn(page, "reviewer");
  await openTab(page, 4, "voices");
  await page.waitForSelector("text=Accord entre les deux");
  expect(await at(page, "read-contributions").count() === 0 && await page.locator('[data-testid="tab-linkage"]').count() === 0,
    "a reviewer sees codes and agreement, never a contribution nor a name");
  await signOut(page);
  await signIn(page, "admin");
  await page.click('[data-testid="tab-uploads"]');
  await page.waitForSelector('[data-testid="uploads"] tbody tr');
  await shot(page, "fr-uploads");
  const files = page.locator('[data-testid="uploads"] tbody tr'), before = await files.count();
  await files.first().locator("button").click();
  await page.waitForFunction((n) => document.querySelectorAll('[data-testid="uploads"] tbody tr').length === n - 1, before);
  expect(before === 5, "an administrator lists and deletes the files sent");
  await browser.close();
  console.log(JSON.stringify({ ok: true, steps: results.steps.length, foreign_requests: results.foreign_requests.length, page_errors: results.page_errors.length }));
}

main().catch((error) => { console.error(error, results); process.exit(1); });
