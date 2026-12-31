// The only place that talks to the server. Requests go to the application's own origin.

export type Role = "administrator" | "analyst" | "reviewer" | "decision_maker" | "evaluator";
export type Lang = "en" | "fr";
export type Localised = Partial<Record<Lang, string>>;

export interface Me { id: number; username: string; role: Role; roles: Role[]; version: string; llm_configured: boolean; study_drafts: boolean; personal: boolean;
  /** What the test of the model of this computer found, by use. Empty on a server. */
  model_verdicts: Record<string, string>;
  /** Set by the view of a received study: only a reviewer's decisions are offered. */
  received?: boolean }
/** What an account may do. The person who evaluates alone on their computer holds several roles. */
export const can = (me: Me, role: Role): boolean => me.roles.includes(role);
/** Accepted results that only the person who made the analysis has reviewed. */
export interface SamePerson { people: string[]; findings: string[]; accepted: number }
export interface RunInfo {
  id: number; study_id: number; run_id: string; status: string; created_by: string; created_at: string;
  summary: { units?: number; k?: number; findings?: number | Record<string, number>; tables?: number; withheld_cells?: number;
             structure_retained?: boolean };
  signed_off: boolean;
  /** Not for a decision-maker, nor for a run that is not finished. */
  stage: Stage | null;
  /** How many findings the account may read: on the page of studies. */
  findings?: number | null;
}
export interface Study { id: number; title: string; pack: string; policy: Localised; created_by: string; runs: RunInfo[]; received: { by: string; round: number } | null }
export interface PackInfo { id: string; title: Localised; version: string; min_cell: number; sources: string[] }
export interface Job { id: number; kind: string; run: number; status: string; step: string; error: string;
                       result: Record<string, number> }
export interface Limit { id: string; family: string; limit: string; limit_fr?: string }
export interface Signoff { reviewer: string; at: string }
/** Where a run stands: the step that comes next, the page that it opens and the role that it waits for. */
export type Step = "" | "lock_plan" | "wait" | "repair_plan" | "decide" | "sign_off" | "read" | "answer";
export interface Stage { plan: "none" | "open" | "running" | "stopped" | "locked"; pending: number; signed: boolean; next: Step; page: string; role: Role | "" }
export interface Overview extends RunInfo {
  study: { id: number; title: string; pack: Localised; unit: Localised };
  min_cell: number; tables: string[]; withheld_cells: number; reports: string[]; reviewed_reports: string[];
  questions: number; linkage: boolean; contributions: boolean; finding_counts: Record<string, number>; limits: Limit[]; signoff: Signoff | null;
  same_person: SamePerson | null; elsewhere: { name: string; code: string; results: number }[];
  /** Opened from the file of somebody else: results to decide on, and no data. */
  received: boolean;
  registry: { run_id?: string; seed?: number; mode?: string; code_version?: string; created_at?: string };
}
export type Cell = string | number | boolean | null;
export type Row = Record<string, Cell>;
export interface Table { name: string; columns: string[]; rows: Row[]; counts: string[]; withheld_cells: number }
/** A line of the journal of preparation: what was done to the data, never a value. */
export interface JournalLine { seq?: number; step: Localised; source: string; operation: string; message: Localised; counts: Record<string, number>; counted: Localised }
export interface FilterState { status: string; decided_by: string; evidence: Localised[] }
export interface Statistic { id: string; name: string; group: string; value: number | null; unit: string;
                             numerator_n: number | null; denominator_n: number | null; suppressed: boolean; label: Localised; unit_label: Localised }
export interface Review { decision: string; reviewer: string; comment: string; name: string; at: string }
export interface Finding {
  id: string; kind: string; status: string; reason: string; name?: string;
  statement: { text: Localised }; statistics: Statistic[]; limits: string[]; functions: string[];
  filters: Record<"statistical" | "robustness" | "interpretability" | "expert", FilterState>;
  expert_questions: Localised[]; subject: Record<string, Cell>; review: Review | null;
  robustness: Record<string, unknown>;
  questions?: string[]; simulation?: Simulation; cost?: Cost; mention?: Localised;
  document?: DocumentEvidence; qualitative?: Theme;
  family?: string; impact?: Impact; plan?: { status: string; role: string };
  signatures?: { given: number; needed: number };
}
/** What a document says: the claim read by the model, and the document's own words with their place. */
export interface DocumentEvidence {
  question: string; claim: string; language: Lang; wording: "model" | "quotation"; model: string; kept_by: string;
  sources: { document: string; title: string; section: string; page: number | null; last_page: number | null; passage: string; quote: string }[];
}
/** A theme of the contributions: a code of an approved codebook, and how far its coding can be trusted. */
export interface Theme {
  code: string; label: { en: string; fr?: string }; definition: string; diagnostics: Diagnostic[];
  codebook: { hash: string; approved_by: string; at: string; codes: number };
  coding: { model: string; contributions: number; coded: number; not_coded: number };
  agreement: { contributions: number; kappa: number | null; coded_by: string;
               by_language: Record<string, { contributions: number; kappa: number | null }> };
}
export interface Impact {
  estimate: string; detected: boolean; design: { id: string; label: Text2 };
  estimand: { text: Text2; population: Text2; period: { from: string; to: string }; unit_of_effect: string };
  uncertainty: { interval: [string, string]; inference: { method: string; note?: Text2 } };
  reference_estimates: { label: Text2; estimate: string }[];
  assumptions: { id: string; label: Text2 }[];
  diagnostics: Diagnostic[];
  sensitivity: { text?: Text2 };
}
export interface Diagnostic { id: string; label: Text2; value: number | null; threshold: Record<string, number>;
  verdict: "pass" | "fail" | "not_applicable"; on_fail: string }
export interface Simulation {
  alternative: { id: string; label: Text2; rule: Text2 }; current: Text2; population: Text2;
  coverage: "wider" | "beneficiaries"; take_up: { source: "observed" | "assumed" | "full"; value: number; origin: string };
  diagnostics: Diagnostic[]; assumptions: Text2[];
}
export interface Cost {
  basis: "finding" | "assumption"; rests_on: string[]; currency: string; price_year: number; base_year: number;
  years: { year: number; stated: number; constant: number; discounted: number; reached: number | null }[];
  entered: { what: Text2; value: number | null; source: string }[];
  assumptions: Text2[]; not_valued: Text2[]; diagnostics: Diagnostic[];
}
export type Checklist = Record<string, { answer: string; comment: string }>;
export interface PlanEntry {
  question: string; method: string; dataset: string; primary_outcome: string | null;
  secondary_outcomes?: string[]; subgroups?: string[]; parameters?: Record<string, unknown>;
  alpha?: number; multiplicity?: string;
}
export interface PlanMethod {
  id: string; family: string; title: Localised; answers: string[]; datasets: string[]; verdict: "F" | "C" | "N" | null;
  reason: Localised; parameters: { properties?: Record<string, unknown> };
}
export interface PlanOptions {
  methods: PlanMethod[]; earlier: { run: number; hash: string; at: string }[];
  questions: { id: string; type: string; text: Localised; primary: string | null; secondary: string[] }[];
  indicators: { id: string; label: Localised; dataset: string }[];
  datasets: Record<string, { shape: string; roles: Record<string, string[]>; groups: string[] }>;
}
export interface PlanBody { entries: PlanEntry[]; amends: number | null; reason: string }
/** A study being declared: the policy, the files and their columns, the questions. */
export interface DraftColumn { header: string; name: string; use: boolean; type: string; identifier: string; role: string; when: string; yes: string; no: string; description?: string }
export interface DraftTable {
  id: string; file: string; shape: string; columns: DraftColumn[]; sheet?: string | null; skip_rows?: number; description?: string;
  frequency?: string | null; entity?: Localised; entity_kind?: string; publication?: string; separator?: string; decimal?: string;
  encoding?: string; steps?: Record<string, unknown>[];
  link?: { left: string; right: string; method: string; ignore_words: string[] } | null;
}
export interface DraftContent {
  policy?: Record<string, unknown>; tables?: DraftTable[]; documents?: string[]; names?: string;
  evaluation?: object; economics?: object; planning?: Planning;
}
/** An evaluation planned before its data: what is expected, version by version. */
export interface PlannedFigure { value?: number; low?: number; high?: number; source: string }
export interface ExpectedRecord { name: string; label: Localised; role: string; when: string }
export interface ExpectedFile {
  id: string; shape: string; description?: string; holder?: string; available?: string; records: ExpectedRecord[]; frequency?: string | null;
  inside?: number | null; outside?: number | null; groups_inside?: number | null; groups_outside?: number | null; before?: number | null; after?: number | null;
  waves?: number; leave?: boolean; near?: number | null; graded?: boolean;
}
export type FigureName = "level" | "spread" | "matters" | "take_up" | "loss" | "alike_in_group" | "alike_next" | "alike_far";
export type PlannedSize = { indicator: string; kind: "mean" | "share" } & Partial<Record<FigureName, PlannedFigure>>;
export interface PlanningVersion { id: string; name: Localised; assignment: Record<string, unknown> & { mechanism?: string }; files: ExpectedFile[]; sizes: PlannedSize[]; chosen: Record<string, string> }
export interface Planning { versions: PlanningVersion[]; retained: string; calendar: { when: string; text: Localised }[]; protection: Localised | Record<string, never>; ethics: Localised | Record<string, never> }
type Said = Partial<Localised>;
export interface PlannedDesign { design: string; title: Localised; verdict: "F" | "C" | "N"; reason: Localised; remedy: Said; time: Said; conditions: { row: string; text: Localised; time: Said }[] }
export interface SizeFound { question: string; design: string; indicator: string; kind: string; smallest: { low: number; high: number } | null; enough: "yes" | "no" | "depends" | null;
                             needed: { low: Record<string, number>; high: Record<string, number> } | null; why: Said; notes: Localised[] }
export interface AskedFile { file: string; shape: string; description: string; holder: string; records: { name: string; label: Said; role: string; when: string; fails: string[] }[];
                             missing: { roles: string[]; questions: string[] }[] }
export interface PlanningState {
  versions: { id: string; name: Localised; data: AskedFile[]; advice: { if: Localised; designs: PlannedDesign[]; sizes: SizeFound[]; unanswerable: string[];
    questions: { question: string; text: Localised; type: string; answerable: boolean; feasible: { design: string; verdict: string }[]; not_feasible: { design: string; reason: Localised; remedy: Said; time: Said }[] }[] } }[];
  retained: string; open: { id: string; about: string; text: Localised; blocking: boolean }[]; changed: boolean;
  seals: { number: number; at: string; by: string; hash: string; reason: string }[];
}
export interface SinceProtocol {
  seal: { number: number; at: string; by: string; hash: string } | null; history?: { number: number; at: string; reason: string; parent: string | null }[];
  compared?: { locked: boolean; files: { file: string; description: string; arrived: boolean; rows: { what: string; expected: number; found: number | string; same: boolean }[] }[];
    designs: { question: string; design: string; title: Localised; expected: string; found: string; reason: Said; kind: string; smallest: { low: number; high: number } | null; smallest_found: number | null }[];
    analyses: { what: string; question: string; method: string; fields: string[] }[] };
}
export interface FileInfo { name: string; size: number; kind: string; at: string }
export interface ColumnInfo { header: string; name: string; type: string; empty_pct: number; distinct: number; period: boolean; identifier: string; reasons: string[]; yes?: string; no?: string;
  /** What a file of Stata, SPSS or Parquet says of its own column, and what was done to its values. */
  label?: string; declared_missing?: number; labelled?: boolean; codes_left?: number }
export interface Proposal { field: string; value: string; span: string }
export interface Vocabulary {
  kinds: string[]; mechanisms: string[]; criteria: string[]; levels: string[]; question_types: string[]; roles: Record<string, string[]>;
  steps: Record<string, { fields: Record<string, { type?: string }>; required: string[] }>; uploads: boolean; llm: boolean;
}
type Where = { sheet: string | null; skip_rows: number; headers?: string[]; shape?: string };
type Values = Record<string, { shown: boolean; values?: { value: string; rows: number }[]; quartiles?: number[]; others?: number }>;
export interface Checked { units: number; datasets: Record<string, Record<string, string | number>>; undeclared: string[]; questions: number;
                           journal: JournalLine[] }
/** Documents of a run, the questions put to them, and the passages that answer. */
export interface Answered {
  id: string; question: string; question_id: string; found: boolean; text: string; reason: string; kept: boolean;
  claims: { text: string; sources: { passage: string; quote: string }[] }[]; nearest: { passage: string }[];
}
export interface LibraryState {
  documents: { id: string; title: string; kind: string; passages: number; unread_pages: number; withheld_passages: number }[];
  answers: Answered[]; passages: Record<string, { section: string; page: number | null; last_page: number | null; text: string }>; llm: boolean;
}
export interface Code { id: string; label: { en: string; fr?: string }; definition: string; include: string; exclude: string; examples?: string[] }
export interface VoicesState {
  contributions: number; groups: string[]; languages: string[]; codebook: { approved_by: string; codes: Code[] } | null; proposal: Code[] | null;
  coding: { model: string | null; complete: boolean | null; coded: number | null; not_coded: number | null } | null;
  sample: { drawn: number; done: number; needed: number; coded_by: string } | null;
  agreement: { code: string; contributions: number; kappa: number | null; by_language: Record<string, { contributions: number; kappa: number }> }[];
  min_kappa: number; llm: boolean;
}
export interface Plan {
  entries: PlanEntry[]; stopped: string;
  lock: { hash: string; at: string; by: string } | null; waiting: string[];
  deviations: { id: string; what: string; why: string; by: string }[];
  questions: Record<string, Partial<Text2>>; outcomes: Record<string, Partial<Text2>>; methods: Record<string, Text2>;
}
export interface FindingsDoc { findings: Finding[]; limits: Limit[]; signoff: Signoff | null; min_cell: number;
                              checklist?: Record<string, Text2> }
export interface Claim { text: string; cites: string[]; figures: string[] }
export interface Draft {
  id: string; kind: string; language: Lang; source: string; title?: string; claims?: Claim[];
  segment?: string; name?: string; aggregate_view?: Claim; structural_view?: Claim; limit_id?: string;
  question?: Claim; readings?: string[];
  recommendation?: { horizon: 1 | 2 | 3; actor: string; rests_on: string[]; cost_and_legal_feasibility: string;
                     dependencies: string[]; robustness_of_finding: string; equity_incidence: string;
                     status_note: string };
  review: { state: string; reviewer: string | null; at: string | null };
  generation: { model: string; prompt_version: string };
}
export type Paired = Row;
export interface RunSide { run_id: string; created_at: string; k: number | null; stability: number | null;
                           units: number | null; silhouette: number | null }
export interface Comparison {
  a: RunSide; b: RunSide; same_data: boolean; same_pack_version: boolean; note: Localised;
  cohort_composition: Paired[]; survival_signal: Paired[]; cohort_sizes: Paired[];
  segment_agreement: { available: boolean; reason?: Localised; common_units?: number; only_in_a?: number;
                       only_in_b?: number; ari?: number; same_segment_share_pct?: number };
}
export interface Account { id: number; username: string; role: Role; active: boolean }
export type AnswerState = "answered" | "awaiting" | "not_credible" | "not_retained" | "unanswerable" | "no_method"
  | "pending_method" | "can_be_run" | "planned" | "not_planned";
export interface Answer {
  question: string; criterion: string; type: string; text: Localised; state: AnswerState; described: boolean;
  findings: { id: string; status: string; kind: string; statement: Localised; named: boolean; role: string }[];
  outcomes: { id: string; role: "primary" | "secondary"; label: Localised; unit: string }[];
  planned: { id: string; title: Localised }[];
  possible: { design: string; title: Localised; verdict: "F" | "C"; reason: Localised; conditions: { row: string; text: Localised }[] }[];
  blocked: { design: string; title: Localised; reason: Localised; remedy: Localised }[];
}
/** The text of a question, by section, with who wrote each one. */
export interface ReadingClaim { text: string; cites: string[]; mention: string; point?: string }
export interface ReadingDraft { claims: ReadingClaim[]; model: string; state: string; reviewer: string; stands: boolean; waiting: boolean }
export interface ReadingSection {
  id: string; title: string; by: "rules" | "model"; claims?: ReadingClaim[]; items?: string[]; reasons?: string[];
  step?: string; label?: string; model?: string; reviewer?: string; state?: string; draft?: ReadingDraft;
}
export interface ReadingPoint { id: string; title: string; text: string; done: boolean; comment: string; in_report: boolean; by: string }
export interface Reading {
  question: string; template: string; language: string; title: string; state: AnswerState; sections: ReadingSection[];
  others: number; points: ReadingPoint[];
}
export interface PolicyIntake {
  title: Localised; summary: Localised; kind: string; jurisdiction: string | null;
  applies_to: { level: string; entity: { label?: Localised }; eligibility: { text: Localised } } | null;
  timing: { announced: string | null; start: string | null; end: string | null; phases: { id: string; start: string; covers: Localised }[] };
  assignment: { mechanism: string }; objectives: { id: string; text: Localised }[];
  intended_outcomes: { id: string; text: Localised }[]; concurrent_events: { date: string; text: Localised }[];
}
export interface Theory {
  nodes: { id: string; level: "input" | "activity" | "output" | "outcome" | "impact"; text: Localised }[];
  links: { source: string; target: string; assumption: Localised }[]; external_factors: { id: string; text: Localised }[];
}
/** A review from another computer: what was sent and answered, or what was decided on a received study. */
export interface Exchange {
  received: { title: string; by: string; at: string; round: number; quotes: boolean; opened_at: string } | null;
  holds?: { findings: number; quotes: string[]; tables: number; evidence: number; texts: number; plan: boolean; decisions: number } | null;
  sent?: { round: number; at: string; by: string; quotes: boolean; size: number }[];
  answers?: { round: number; name: string; code: string; own: boolean; recorded_at: string; decisions: number; signed_off: boolean }[];
  code?: string; total?: number; decided?: { decisions: number; evidence: number; texts: number }; signed_off?: boolean; answer?: boolean;
}
export interface AnswerShown {
  name: string; at: string; code: string; own: boolean; round: number; skipped: string[]; signoff: string | null; known: { name: string; at: string }[];
  decisions: { finding: string; decision: string; comment: string; name: string; statement: Localised }[];
  evidence: { id: string; decision: string }[]; texts: { question: string; section: string; state: string }[];
}
export interface AnswerRecorded { signed_off: boolean; waiting: number; decisions: number; skipped: string[]; name: string }
/** The theory of change with what a reviewer accepted on each link: states of a closed list, never a score. */
export type LinkState = "unexamined" | "contradicted" | "mixed" | "unsettled" | "supported";
export interface PlacedEvidence {
  id: string; target: string; finding: string; says: string; why: Partial<Localised>; by: string; at: string; state: string; reviewer: string; comment: string;
  mention: Localised; certainty: Partial<Localised>;
}
export interface TheoryState {
  theory: Theory; links: Record<string, LinkState>; factors: Record<string, LinkState>; steps: Record<string, { state: string; findings: string[] }>;
  evidence: PlacedEvidence[]; alone: string[]; findings: { id: string; statement: Localised; kind: string; detected: boolean | null; settles: string[] | null }[]; states: LinkState[]; says: string[];
}
/** A recommendation that is followed up, as it stands, with every change made to it. */
export interface Followed {
  id: number; run: number; study_id: number; draft: string; title: string; text: string; language: string; rests_on: string[];
  lost: string[]; status: string; owner: string; due: string; overdue: boolean; created_by: string; created_at: string;
  history: { at: string; by: string; role: string; status: string; owner: string; due: string; note: string }[];
}
export interface AuditEvent { id: number; at: string; actor: string; role: string; action: string;
                              study: number | null; run: number | null; detail: Record<string, unknown> }
export interface LLMSettings { base_url?: string; model?: string; embedding_model?: string; context_tokens?: number }

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function call<T>(method: string, path: string, body?: unknown, more: Record<string, string> = {}): Promise<T> {
  const response = await fetch(path, {
    method,
    credentials: "same-origin",
    headers: { "X-Requested-With": "polisight", ...more, ...(body === undefined ? {} : { "Content-Type": "application/json" }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const data = await response.json();
      detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
    } catch { /* not JSON */ }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

/** The assistant of the language model, another program: each request carries the code of its address. */
export interface InstalledModel {
  model: string; name: string; model_id: string; engine_version: string; origin: string; verdicts: Record<string, string>;
  tested_at: string; report: { name: string; value: string; verdict: string }[];
}
export interface SetupModel {
  id: string; name: string; size: number; computer_gb: number; uses_memory_gb: number;
  consent: { name: string; site: string; size: number; licence: string; licence_url: string }[];
}
export interface SetupState {
  computer: { memory_gb: number | null; cores: number; free_disk: number; card: string }; recommended: string | null;
  engine: { windows: boolean; program: string | null; version: string }; models: SetupModel[]; installed: InstalledModel | null;
  folder: string; used: number;
  work: { doing: string; item: string; done: number; total: number; speed: number; error: string; problem: string; stopped: boolean; busy: boolean };
}
export const setupApi = (code: string) => {
  const send = <T,>(method: string, path: string, body?: unknown) => call<T>(method, `/api/setup${path}`, body, { "X-Setup-Code": code });
  return {
    state: () => send<SetupState>("GET", ""),
    download: (model: string) => send<unknown>("POST", "/download", { model, consent: true }),
    from: (folder: string) => send<unknown>("POST", "/from", { folder }),
    prepare: (folder: string, model: string) => send<unknown>("POST", "/prepare", { folder, model }),
    test: () => send<unknown>("POST", "/test"), stop: () => send<unknown>("POST", "/stop"),
    remove: () => send<unknown>("POST", "/remove"), close: () => send<unknown>("POST", "/close"),
  };
};

/** Send a file as it is, in the body of the request. */
async function send<T>(path: string, file: File): Promise<T> {
  const response = await fetch(`${path}${path.includes("?") ? "&" : "?"}name=${encodeURIComponent(file.name)}`, {
    method: "POST", credentials: "same-origin", body: file,
    headers: { "X-Requested-With": "polisight", "Content-Type": "application/octet-stream" },
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new ApiError(response.status, typeof data.detail === "string" ? data.detail : response.statusText);
  return data as T;
}
const fileOf = (draft: number, name: string) => `/api/drafts/${draft}/files/${encodeURIComponent(name)}`;

export const api = {
  me: () => call<Me>("GET", "/api/me"),
  login: (username: string, password: string) => call<Account>("POST", "/api/auth/login", { username, password }),
  logout: () => call<{ ok: boolean }>("POST", "/api/auth/logout"),
  packs: () => call<PackInfo[]>("GET", "/api/packs"),
  studies: () => call<Study[]>("GET", "/api/studies"),
  createStudy: (title: string, pack: string, data_dir: string) =>
    call<{ id: number }>("POST", "/api/studies", { title, pack, data_dir }),
  startRun: (study: number, seed: number | null) =>
    call<{ run: number; job: number }>("POST", `/api/studies/${study}/runs`, { seed }),
  job: (id: number) => call<Job>("GET", `/api/jobs/${id}`),
  personal: () => call<{ personal: boolean; first_start?: boolean }>("GET", "/api/personal"),
  firstStart: (code: string, username: string, password: string) =>
    call<unknown>("POST", "/api/personal/first-start", { code, username, password }),
  computer: () => call<{ home: string; address: string; pdf: boolean; demonstrations: { id: string; title: Localised }[] }>("GET", "/api/personal/computer"),
  addDemonstration: (pack: string, lang: Lang) => call<{ study: number; run: number; job: number }>("POST", "/api/personal/demonstration", { pack, lang }),
  privateModel: () => call<{ installed: InstalledModel | null; own_server: boolean; running: boolean; problem: string; assistant: string | null }>("GET", "/api/personal/model"),
  openAssistant: () => call<unknown>("POST", "/api/personal/model/assistant"),
  stopPoliSight: () => call<unknown>("POST", "/api/personal/stop"),
  stopJob: (id: number) => call<{ status: string }>("POST", `/api/jobs/${id}/stop`),
  run: (id: number) => call<Overview>("GET", `/api/runs/${id}`),
  table: (run: number, name: string) => call<Table>("GET", `/api/runs/${run}/tables/${name}`),
  findings: (run: number) => call<FindingsDoc>("GET", `/api/runs/${run}/findings`),
  quality: (run: number) => call<{ journal: JournalLine[] }>("GET", `/api/runs/${run}/quality`),
  review: (run: number, finding: string, decision: string, comment: string, name: string, checklist?: Checklist) =>
    call<Review>("POST", `/api/runs/${run}/findings/${finding}/review`, { decision, comment, name, checklist }),
  plan: (run: number) => call<Plan>("GET", `/api/runs/${run}/plan`),
  continuePlan: (run: number) => call<{ job: number }>("POST", `/api/runs/${run}/plan/continue`),
  lockPlan: (run: number, body: PlanBody) => call<{ job: number }>("POST", `/api/runs/${run}/plan`, body),
  planOptions: (run: number) => call<PlanOptions>("GET", `/api/runs/${run}/plan/options`),
  checkPlan: (run: number, body: PlanBody) => call<{ ok: boolean; problem?: string }>("POST", `/api/runs/${run}/plan/check`, body),
  vocabulary: () => call<Vocabulary>("GET", "/api/vocabulary"),
  studyDrafts: () => call<{ id: number; title: string; created_by: string; study: number | null; planning: boolean; updated_at: string }[]>("GET", "/api/drafts"),
  openDraft: (title: string) => call<{ id: number }>("POST", "/api/drafts", { title }),
  draft: (id: number) => call<{ id: number; title: string; study: number | null; content: DraftContent; files: FileInfo[] }>("GET", `/api/drafts/${id}`),
  saveDraft: (id: number, content: DraftContent) => call<{ ok: boolean }>("PUT", `/api/drafts/${id}`, { content }),
  dropDraft: (id: number) => call<{ ok: boolean }>("DELETE", `/api/drafts/${id}`),
  uploadFile: (draft: number, file: File) => send<{ name: string }>(`/api/drafts/${draft}/files`, file),
  deleteFile: (draft: number, name: string) => call<{ ok: boolean }>("DELETE", fileOf(draft, name)),
  sheets: (draft: number, name: string) => call<{ sheets: string[] }>("GET", `${fileOf(draft, name)}/sheets`),
  columns: (draft: number, name: string, where: Where) =>
    call<{ rows: number; columns: ColumnInfo[]; unread: { header: string; reason: string }[]; separator?: string; decimal?: string; encoding?: string }>("POST", `${fileOf(draft, name)}/columns`, where),
  columnValues: (draft: number, name: string, where: Where) => call<Values>("POST", `${fileOf(draft, name)}/values`, where),
  suggestColumns: (draft: number, name: string, where: Where) =>
    call<{ suggestions: { header: string; role: string; when: string }[]; reason: string }>("POST", `${fileOf(draft, name)}/suggest`, where),
  readPolicy: (draft: number, text: string, language: Lang) =>
    call<{ proposals: Proposal[]; reason: string }>("POST", `/api/drafts/${draft}/intake`, { text, language }),
  checkDraft: (id: number) => call<Checked>("POST", `/api/drafts/${id}/check`),
  createFromDraft: (id: number) => call<{ study: number; pack: string }>("POST", `/api/drafts/${id}/create`),
  planningWords: () => call<{ roles: Record<string, string[]>; versions: number; pdf: boolean }>("GET", "/api/planning/vocabulary"),
  planning: (draft: number) => call<PlanningState>("GET", `/api/drafts/${draft}/planning`),
  sealProtocol: (draft: number, reason: string) => call<{ seal: { number: number } }>("POST", `/api/drafts/${draft}/protocol`, { reason }),
  takePicture: (run: number, body: { chart: string; kind: string; result: string }) => call<{ ok: boolean }>("POST", `/api/runs/${run}/pictures`, body),
  tableFile: (run: number, name: string, kind: "xlsx" | "csv", lang: string) => `/api/runs/${run}/tables/${name}/file?kind=${kind}&lang=${lang}`,
  workbook: (run: number, lang: string) => `/api/runs/${run}/workbook?lang=${lang}`,
  exchange: (run: number) => call<Exchange>("GET", `/api/runs/${run}/exchange`),
  askReview: (run: number, quotes: boolean) => call<{ round: number; size: number }>("POST", `/api/runs/${run}/exchange/requests`, { quotes }),
  requestFile: (run: number, round: number) => `/api/runs/${run}/exchange/requests/${round}`,
  openReview: (file: File) => send<{ study: number; run: number; kept: number; again: boolean }>("/api/exchange/received", file),
  writeAnswer: (run: number, name: string) => call<{ ok: boolean }>("POST", `/api/runs/${run}/exchange/answer`, { name }),
  answerFile: (run: number) => `/api/runs/${run}/exchange/answer`,
  readAnswer: (run: number, file: File) => send<AnswerShown>(`/api/runs/${run}/exchange/answers`, file),
  recordAnswer: (run: number, file: File) => send<AnswerRecorded>(`/api/runs/${run}/exchange/answers?record=true`, file),
  theory: (run: number) => call<TheoryState>("GET", `/api/runs/${run}/theory`),
  placeEvidence: (run: number, body: { target: string; finding: string; says: string; why: Partial<Localised> }) => call<{ id: string }>("POST", `/api/runs/${run}/theory`, body),
  actOnEvidence: (run: number, id: string, action: "accept" | "reject" | "withdraw") => call<{ ok: boolean }>("POST", `/api/runs/${run}/theory/${id}/${action}`, {}),
  sinceProtocol: (run: number) => call<SinceProtocol>("GET", `/api/runs/${run}/protocol`),
  library: (run: number) => call<LibraryState>("GET", `/api/runs/${run}/library`),
  addDocument: (run: number, file: File) => send<{ id: string }>(`/api/runs/${run}/library/files`, file),
  askLibrary: (run: number, body: { question: string; question_id: string; language: Lang }) => call<{ job: number }>("POST", `/api/runs/${run}/library/ask`, body),
  keepAnswer: (run: number, answer: string) => call<{ job: number }>("POST", `/api/runs/${run}/library/keep`, { answer }),
  voices: (run: number) => call<VoicesState>("GET", `/api/runs/${run}/voices`),
  proposeCodebook: (run: number) => call<{ job: number }>("POST", `/api/runs/${run}/voices/propose`),
  approveCodebook: (run: number, codes: Code[]) => call<{ hash: string }>("POST", `/api/runs/${run}/voices/codebook`, { codes }),
  codeContributions: (run: number) => call<{ job: number }>("POST", `/api/runs/${run}/voices/code`),
  drawSample: (run: number) => call<{ drawn: number }>("POST", `/api/runs/${run}/voices/sample`, {}),
  nextContribution: (run: number) => call<{ drawn: number; done: number; id: string | null; text: string; codes: Code[] }>("GET", `/api/runs/${run}/voices/sample`),
  codeByHand: (run: number, id: string, codes: string[]) => call<{ done: number }>("POST", `/api/runs/${run}/voices/sample/${id}`, { codes }),
  writeThemes: (run: number) => call<{ job: number }>("POST", `/api/runs/${run}/voices/themes`),
  readContributions: (run: number, code: string) =>
    call<{ total: number; contributions: { id: string; group: string; text: string }[] }>("GET", `/api/runs/${run}/voices/read/${code}`),
  linkage: (run: number) => call<{ queue: { link: string; name: string; nearest: string[]; decided: string | null }[]; later: number | null }>("GET", `/api/runs/${run}/linkage`),
  decideName: (run: number, link: string, name: string, unit: string) => call<{ decided: number }>("POST", `/api/runs/${run}/linkage`, { link, name, unit }),
  uploads: () => call<{ enabled: boolean; files: (FileInfo & { draft: number; title: string })[] }>("GET", "/api/admin/uploads"),
  signoff: (run: number) => call<Signoff>("POST", `/api/runs/${run}/signoff`),
  drafts: (run: number) => call<Draft[]>("GET", `/api/runs/${run}/drafts`),
  generate: (run: number, tasks: string[], language: Lang) =>
    call<{ job: number }>("POST", `/api/runs/${run}/drafts/generate`, { tasks, language }),
  reviewDraft: (run: number, draft: string, state: string) =>
    call<Draft>("POST", `/api/runs/${run}/drafts/${draft}/review`, { state }),
  questions: (run: number) => call<{ policy: PolicyIntake; theory: Theory; questions: Answer[] }>("GET", `/api/runs/${run}/questions`),
  readings: (run: number, lang: Lang) =>
    call<{ model: boolean; readings: Record<string, Reading> }>("GET", `/api/runs/${run}/readings?lang=${lang}`),
  draftReadings: (run: number, language: Lang, questions: string[] | null, may_wait: boolean) =>
    call<{ job: number }>("POST", `/api/runs/${run}/readings/generate`, { language, questions, may_wait }),
  reviewReading: (run: number, question: string, section: string, body: { state: string; language: Lang; claims?: ReadingClaim[] }) =>
    call<{ ok: boolean }>("POST", `/api/runs/${run}/readings/${question}/${section}/review`, body),
  notePoint: (run: number, question: string, point: string, body: { done: boolean; comment: string; in_report: boolean }) =>
    call<unknown>("PUT", `/api/runs/${run}/readings/${question}/points/${point}`, body),
  recommendations: () => call<{ statuses: string[]; recommendations: Followed[] }>("GET", "/api/recommendations"),
  follow: (run: number, body: { draft?: string; title?: string; text?: string; rests_on?: string[]; language?: string }) =>
    call<{ id: number }>("POST", `/api/runs/${run}/recommendations`, body),
  changeRecommendation: (id: number, body: { status: string; owner: string; due: string; note: string }) =>
    call<{ status: string }>("POST", `/api/recommendations/${id}/history`, body),
  advice: (run: number) => call<Advice>("GET", `/api/runs/${run}/advice`),
  compare: (a: number, b: number) => call<Comparison>("GET", `/api/compare?a=${a}&b=${b}`),
  users: () => call<Account[]>("GET", "/api/admin/users"),
  addUser: (username: string, role: string, password: string) =>
    call<Account>("POST", "/api/admin/users", { username, role, password }),
  patchUser: (id: number, change: { role?: string; active?: boolean; password?: string }) =>
    call<Account>("PATCH", `/api/admin/users/${id}`, change),
  audit: (limit: number, offset: number) =>
    call<{ total: number; events: AuditEvent[] }>("GET", `/api/admin/audit?limit=${limit}&offset=${offset}`),
  llm: () => call<LLMSettings>("GET", "/api/admin/llm"),
  setLlm: (base_url: string, model: string, embedding_model: string) =>
    call<LLMSettings>("PUT", "/api/admin/llm", { base_url, model, embedding_model }),
  clearLlm: () => call<{ ok: boolean }>("DELETE", "/api/admin/llm"),
  checkLlm: () => call<{ running: boolean }>("POST", "/api/admin/llm/check"),
  llmChecked: () => call<{ running: boolean; usable: boolean | null; lines: string[] }>("GET", "/api/admin/llm/check"),
};

/** Poll a job until it ends; `onStep` receives each state. */
export async function waitForJob(id: number, onStep: (job: Job) => void): Promise<Job> {
  for (;;) {
    const job = await api.job(id);
    onStep(job);
    if (["done", "failed", "stopped"].includes(job.status)) return job;
    await new Promise((resolve) => setTimeout(resolve, 700));
  }
}

export type Text2 = Record<Lang, string>;
export interface Advice {
  note: string; intake_undeclared: string[]; unanswerable: string[];
  designs: {
    design: string; title: Text2; dataset: string; verdict: "F" | "C" | "N"; row: string; reason: Text2;
    remedy: Partial<Text2>; conditions: { row: string; text: Text2 }[]; rank: number;
    minimum_detectable_effect?: { in_standard_deviations: number | null; in_outcome_units: number | null } | null;
  }[];
  questions: {
    question: string; criterion: string; text: Partial<Text2>; answerable: boolean; preferred: string | null;
    feasible: { design: string; verdict: string }[];
  }[];
  readiness: {
    conditions: { id: string; label: Text2; status: "met" | "partial" | "not_met"; detail: Text2 }[];
    pool: Text2 | null;
    calendar: { cohort: number; window: "complete" | "open"; participants: number | null;
                comparison: number | null; outcome_observed_participants: number | null;
                outcome_observed_comparison: number | null }[];
  } | null;
}
