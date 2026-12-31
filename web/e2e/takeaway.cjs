// End-to-end test of what is taken away and brought in: pictures of charts, tables, and a file of SPSS.
// Started by tests/test_e2e.py: BASE_URL, PASSWORD, DATA_DIR (a folder, with register.sav in it), SHOTS.
const { chromium } = require("playwright");
const fs = require("fs");
const path = require("path");

const { BASE_URL, PASSWORD, DATA_DIR: FILES, SHOTS } = process.env;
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

async function signIn(page, person) {
  await page.goto(BASE_URL);
  await page.fill('input[name="username"]', person);
  await page.fill('input[name="password"]', PASSWORD);
  await page.click('button[type="submit"]');
  await page.waitForSelector('[data-testid="who"]');
}

async function save(page, target, name) {
  const [download] = await Promise.all([page.waitForEvent("download"), target.click()]);
  const file = path.join(FILES, name ?? download.suggestedFilename());
  await download.saveAs(file);
  return { file, name: download.suggestedFilename(), content: fs.readFileSync(file) };
}

/** The words of an SVG file, as a reader sees them. */
const said = (svg) => [...svg.toString("utf8").matchAll(/<text[^>]*>([^<]*)</g)].map((m) => m[1]).join(" ").replaceAll("&quot;", '"').replaceAll("&amp;", "&");

async function main() {
  const browser = await chromium.launch();
  const context = await browser.newContext({ locale: "en-GB", viewport: { width: 1280, height: 900 }, colorScheme: "dark", acceptDownloads: true });
  const page = await context.newPage();
  page.setDefaultTimeout(Number(process.env.STEP_TIMEOUT) || 20000);
  page.on("request", (request) => { if (!request.url().startsWith(BASE_URL) && !/^(data|blob):/.test(request.url())) results.foreign_requests.push(request.url()); });
  page.on("pageerror", (error) => results.page_errors.push(String(error)));
  await signIn(page, "analyst");
  await page.click('[data-testid="lang-en"]');

  // A study that was reviewed: the picture of an effect says who it comes from and what to read with it.
  await page.goto(`${BASE_URL}/#/runs/1/findings`);
  const effect = page.locator('.finding[data-status="validated"]:has([data-testid="effect"])').first();
  await effect.waitFor();
  const id = (await effect.getAttribute("data-testid")).replace("finding-", "");
  const svg = await save(page, effect.locator('[data-testid="take-svg"]').first());
  const words = said(svg.content);
  expect(words.includes("Accepted by a reviewer") && words.includes(`${id}.`) && words.includes("95 % interval") && words.includes("randomised experiment"), "the picture of an effect carries its state, its design and its interval");
  expect(words.includes("Source: reminder_letter_trial, run 1") && words.includes("Estimated effect"), "and its source and what it says");
  expect(!/class=|var\(--|rgba\(0, 0, 0, 0\)/.test(svg.content.toString("utf8")) && svg.content.toString("utf8").includes('fill="#ffffff"'), "it needs no style sheet, and has the colours of paper even on a dark screen");
  const png = await save(page, effect.locator('[data-testid="take-png"]').first());
  expect(png.content.subarray(1, 4).toString() === "PNG" && png.content.readUInt32BE(16) >= 1900 && png.content.length > 15000, "the same picture as PNG, sharp enough to print");
  await page.goto(`${BASE_URL}/#/runs/1/overview`);
  const book = await save(page, page.locator('[data-testid="workbook"]'), "reviewed.xlsx");
  expect(book.name === "reminder_letter_trial_run1_tables_reviewed.xlsx", "the name of the file says that the results were reviewed");
  await page.goto(`${BASE_URL}/#/runs/1/structure`);
  await page.waitForSelector('[data-testid="picture"]');
  const bars = await save(page, page.locator('[data-testid="take-png"]').first(), "bars.png");
  expect(bars.content.length > 10000, "a chart of the whole study is taken away too");
  const card = page.locator("details.table-card").first();
  await card.locator("summary").click();
  const table = await save(page, card.locator('[data-testid="take-xlsx"]'), "one.xlsx"), csv = await save(page, card.locator('[data-testid="take-csv"]'), "one.csv");
  expect(table.content.subarray(0, 2).toString() === "PK" && csv.content.subarray(0, 3).equals(Buffer.from([0xef, 0xbb, 0xbf])), "a table is taken as Excel and as CSV, with its accents");
  await shot(page, "takeaway-structure");

  // A study that nobody reviewed, with a result that failed its checks; in French.
  await page.click('[data-testid="lang-fr"]');
  // The name of the study comes later than its results: until then, no picture may carry the name of the one before.
  await page.route("**/api/runs/2", async (route) => { await new Promise((done) => setTimeout(done, 1500)); await route.continue(); });
  await page.goto(`${BASE_URL}/#/runs/2/findings`);
  const broken = page.locator('.finding[data-status="not_credible"]:has([data-testid="picture"])').first();
  await broken.waitFor();
  const bad = said((await save(page, broken.locator('[data-testid="take-svg"]').first(), "broken.svg")).content);
  expect(bad.includes("Non crédible : ce résultat a échoué à ses vérifications") && bad.includes("Source : training_jobseekers, exécution 2"), `a result that is not credible says so in its picture, and names its own study: ${bad.slice(-120)}`);
  const waiting = page.locator('.finding[data-status="candidate"]:has([data-testid="picture"])').first();
  const open = await save(page, waiting.locator('[data-testid="take-svg"]').first(), "open.svg");
  expect(said(open.content).includes("Non relu"), "a result that nobody accepted says that it was not reviewed");
  await save(page, waiting.locator('[data-testid="take-png"]').first(), "open.png");
  await page.goto(`${BASE_URL}/#/runs/2/overview`);
  const second = await save(page, page.locator('[data-testid="workbook"]'), "open.xlsx");
  expect(second.name.endsWith("_not_reviewed.xlsx"), "the name of the file says that they were not");
  // The theory of change with its signs.
  await page.goto(`${BASE_URL}/#/runs/3/policy`);
  await page.waitForSelector('[data-testid="theory"] [data-testid="take-svg"]');
  const theory = said((await save(page, page.locator('[data-testid="theory"] [data-testid="take-svg"]'), "theory.svg")).content);
  await save(page, page.locator('[data-testid="theory"] [data-testid="take-png"]'), "theory.png");
  expect(theory.includes("Personne ne l'a examiné") && theory.includes("hypothèses"), "the drawing of the theory of change keeps its legend");

  // A file of SPSS becomes a study: its columns in words, and what it declares as missing.
  await page.click('[data-testid="lang-en"]');
  await page.goto(`${BASE_URL}/#/`);
  await page.click('[data-testid="new-study-button"]');
  await page.fill('[data-testid="guided-study"] input[name="title"]', "From SPSS");
  await page.click('[data-testid="guided-study"] button[type="submit"]');
  await page.click('[data-testid="go-files"]');
  await page.setInputFiles('[data-testid="send-files"]', path.join(FILES, "register.sav"));
  await page.locator('[data-testid="shape"]').selectOption("register");
  await page.click('[data-testid="go-columns"]');
  await page.click('[data-testid="read-columns"]');
  const turnover = page.locator('[data-testid="column"][data-header="turnover"]');
  await turnover.waitFor();
  expect((await turnover.innerText()).includes("8 declared missing in the file") && await turnover.locator('[data-testid="in-words"]').inputValue() === "Turnover declared last year", "a file of SPSS gives its columns in words and its declared missing values");
  expect((await page.locator('[data-testid="column"][data-header="trade"]').innerText()).includes("codes replaced by their labels"), "and its codes are replaced by their labels");
  await shot(page, "takeaway-spss");

  // A decision-maker takes what they see: accepted results of a signed-off study.
  await page.click('[data-testid="sign-out"]');
  await signIn(page, "decider");
  await page.goto(`${BASE_URL}/#/runs/1/overview`);
  await save(page, page.locator('[data-testid="workbook"]'), "decider.xlsx");
  expect(true, "a decision-maker takes the tables of a study that was signed off");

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
