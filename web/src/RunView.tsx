import { useContext, useEffect, useState } from "react";
import {
  api, can, waitForJob, type Advice, type Checklist, type Draft, type Finding, type FindingsDoc, type Cost, type Diagnostic, type DocumentEvidence, type Impact, type Theme, type Simulation, type Job, type Lang, type Limit, type Me, type Overview,
  type Row, type Table, type Text2,
} from "./api";
import { BarChart, CutoffChart, EventStudyChart, TwoLinesChart, type SeriesPoint, LineChart, StackedBars,
  type CutoffPoint, type EventRow, type Stack } from "./charts";
import { ExchangeTab } from "./Exchange";
import { useI18n, type I18n } from "./i18n";
import { Path, StudyMenu, type Tab } from "./Menu";
import { Origins, Picture } from "./picture";
import { PlanEditor } from "./PlanEditor";
import { SinceProtocolCard } from "./Planning";
import { PolicyTab, QuestionsTab, TONE as STATE_TONE } from "./Questions";
import { WriteRecommendation } from "./Recommendations";
import { LibraryTab, LinkageTab, VoicesTab } from "./Texts";
import { NoModel } from "./Setup";
import { Async, Badge, DataTable, humanise, JobProgress, numberOf, TableCard, tableName, useLoad } from "./ui";

/** Which view an exported table belongs to. Names come from the engine, not from a study. */
const groupOf = (name: string): Tab => {
  if (name.startsWith("data_quality") || name.startsWith("enrichment")) return "quality";
  if (name.startsWith("atypical")) return "atypical";
  if (name.startsWith("cohort") || name.startsWith("survival")) return "dynamics";
  if (/^(topic|qualitative_)/.test(name)) return "text";
  if (/^(k_selection|stability|agreement|segment_|profile_|selection_)/.test(name)) return "structure";
  return "overview";
};

const tabsFor = (me: Me, overview: Overview): Tab[] => {
  const has = (tab: Tab) => overview.tables.some((name) => groupOf(name) === tab);
  const shown = (["structure", "atypical", "dynamics", "text"] as Tab[]).filter(has);
  if (overview.received) return ["overview", "exchange", "findings", ...(overview.questions > 0 ? ["questions", "policy", "plan"] as Tab[] : []), "advisor", ...shown];
  const tabs: Tab[] = overview.questions > 0 ? ["overview", "questions", "policy"] : ["overview"];
  if (can(me, "analyst")) tabs.push("quality");
  if (can(me, "analyst") && overview.linkage) tabs.push("linkage");
  if (me.role !== "decision_maker") {
    tabs.push("advisor");
    if (overview.questions > 0) tabs.push("plan");
    tabs.push("library");
    if (overview.contributions) tabs.push("voices");
  }
  tabs.push(...shown, "findings", "insights");
  if (me.personal && can(me, "analyst")) tabs.push("exchange");
  if (me.role !== "decision_maker" || overview.reviewed_reports.length > 0) tabs.push("reports");
  if (me.role !== "decision_maker") tabs.push("compare");
  return tabs;
};

function useTables(run: number, overview: Overview, tab: Tab) {
  const names = overview.tables.filter((name) => groupOf(name) === tab);
  return useLoad(async () => {
    const tables = await Promise.all(names.map((name) => api.table(run, name)));
    return Object.fromEntries(tables.map((table) => [table.name, table])) as Record<string, Table>;
  }, [run, tab]);
}

function Tables({ tables, skip = [] }: { tables: Record<string, Table>; skip?: string[] }) {
  return <>{Object.values(tables).filter((table) => !skip.includes(table.name))
    .map((table) => <TableCard key={table.name} table={table} />)}</>;
}

function Note({ children }: { children: string }) {
  return <p className="note">{children}</p>;
}

// ---- overview ------------------------------------------------------------------------

function Tile({ label, value }: { label: string; value: string | number }) {
  return <div className="tile"><span>{label}</span><strong>{value}</strong></div>;
}

/** What the study asks, and how far each answer is. */
function QuestionsCard({ run }: { run: number }) {
  const { t, pick } = useI18n();
  const [value] = useLoad(() => api.questions(run), [run]);
  return (
    <section className="card" data-testid="questions-card">
      <h2>{t("askedTitle")}</h2>
      <Async value={value}>{(data) => (
        <ul className="plain asked">{data.questions.map((one) => (
          <li key={one.question}><a href={`#/runs/${run}/questions`}>{pick(one.text)}</a>
            <Badge tone={STATE_TONE[one.state]}>{t(`state_${one.state}`)}</Badge></li>))}</ul>)}</Async>
    </section>
  );
}

const limitIn = (limit: Limit, lang: Lang): string => (lang === "fr" && limit.limit_fr ? limit.limit_fr : limit.limit);

function OverviewTab({ run, overview }: { run: number; overview: Overview }) {
  const { t, tk, lang, date, num } = useI18n();
  const [tables] = useTables(run, overview, "overview");
  const summary = overview.summary;
  const total = Object.values(overview.finding_counts).reduce((a, b) => a + b, 0);
  return (
    <>
      {overview.stage && !overview.received && <Path stage={overview.stage} run={run} />}
      {!overview.received && !!summary.units && <div className="tiles">
        <Tile label={t("units")} value={num(summary.units)} />
        <Tile label={t("segments")} value={summary.structure_retained === false ? "–" : summary.k ?? "–"} />
        <Tile label={t("findings")} value={total} />
        {overview.withheld_cells > 0 && <Tile label={t("withheldCells")} value={num(overview.withheld_cells)} />}
      </div>}
      <div className="columns">
        {overview.questions > 0 && <QuestionsCard run={run} />}
        {total > 0 && <section className="card">
          <h2>{t("findingsByStatus")}</h2>
          <ul className="plain" data-testid="finding-counts">
            {Object.entries(overview.finding_counts).map(([status, count]) => (
              <li key={status}><Badge tone={status}>{tk("st_", status)}</Badge> {count}</li>
            ))}
          </ul>
          <p data-testid="signoff-state">{overview.signoff
            ? t("signedOffBy", { who: overview.signoff.reviewer, when: date(overview.signoff.at) })
            : t("notSignedOff")}</p>
        </section>}
      </div>
      {overview.limits.length > 0 && <section className="card">
        <h2>{t("limitsRegister")}</h2>
        <ul className="limits">
          {overview.limits.map((limit) => (
            <li key={limit.id}><code>{limit.id}</code> {limitIn(limit, lang)}</li>
          ))}
        </ul>
      </section>}
      <Note>{t("minCellNote", { n: overview.min_cell })}</Note>
      {overview.tables.length > 0 && <p><a href={api.workbook(run, lang)} download data-testid="workbook">{t("takeWorkbook")}</a> <span className="muted small">{t("takeWorkbookHelp")}</span></p>}
      <Async value={tables}>{(found) => Object.keys(found).length > 0
        ? <><h2>{t("otherTables")}</h2><Tables tables={found} /></> : null}</Async>
      <details className="card table-card" data-testid="run-record">
        <summary><span>{t("runRecord")}</span></summary>
        <dl>
          <dt>{t("run")}</dt><dd><code>{overview.registry.run_id}</code></dd>
          <dt>{t("seed").replace(/\s*\(.*\)/, "")}</dt><dd>{overview.registry.seed}</dd>
          <dt>{t("mode")}</dt><dd>{tk("mode_", overview.registry.mode ?? "")}</dd>
          <dt>{t("codeVersion")}</dt><dd><code>{overview.registry.code_version}</code></dd>
          <dt>{t("createdAt")}</dt><dd>{date(overview.created_at)}</dd>
        </dl>
      </details>
    </>
  );
}

// ---- analytic views ------------------------------------------------------------------

function QualityTab({ run, overview }: { run: number; overview: Overview }) {
  const { t, pick } = useI18n();
  const [tables] = useTables(run, overview, "quality");
  const [journal] = useLoad(() => api.quality(run), [run]);
  return (
    <>
      <Async value={tables}>{(found) => <Tables tables={found} />}</Async>
      <section className="card">
        <h2>{t("journal")}</h2>
        <Note>{t("journalNote")}</Note>
        <Async value={journal}>{(data) => (
          <DataTable columns={["seq", "step", "source", "message"]} limit={15}
            rows={data.journal.map((line) => ({ seq: line.seq ?? null, step: pick(line.step), source: line.source, message: pick(line.message) }))} />
        )}</Async>
      </section>
    </>
  );
}

function StructureTab({ run, overview }: { run: number; overview: Overview }) {
  const { t } = useI18n();
  const [tables] = useTables(run, overview, "structure");
  return (
    <>
      <Note>{t("segmentsNotCategories")}</Note>
      <Async value={tables}>{(found) => (
        <>
          <div className="columns">
            {found.segment_stock && (
              <BarChart title={t("segmentShares")} subtitle={t("segmentSharesSub")} unit=" %" max={100}
                        bars={found.segment_stock.rows.map((row) => ({
                          label: String(row.segment), value: numberOf(row, "stock_share_pct"),
                          note: numberOf(row, "stock_n") === null ? undefined : `n = ${row.stock_n}` }))} />
            )}
            {found.k_selection && (
              <LineChart title={t("kSelection")} subtitle={t("kSelectionSub")} xLabel="k"
                         points={found.k_selection.rows.map((row) => ({ x: Number(row.k), y: numberOf(row, "silhouette") }))} />
            )}
            {found.stability && (
              <BarChart title={t("stabilityChart")} subtitle={t("stabilityChartSub")} max={1.12} digits={3}
                        bars={found.stability.rows.map((row) => ({ label: `k = ${row.k}`, value: numberOf(row, "ari_mean") }))} />
            )}
          </div>
          <Tables tables={found} />
        </>
      )}</Async>
    </>
  );
}

function AtypicalTab({ run, overview }: { run: number; overview: Overview }) {
  const { t } = useI18n();
  const [tables] = useTables(run, overview, "atypical");
  return (
    <>
      <Note>{t("atypicalNote")}</Note>
      <Async value={tables}>{(found) => (
        <>{Object.values(found).map((table, index) => <TableCard key={table.name} table={table} open={index === 0} />)}</>
      )}</Async>
    </>
  );
}

const stacksOf = (rows: Row[], by: string, part: string, value: string): { stacks: Stack[]; keys: string[] } => {
  const keys = [...new Set(rows.map((row) => String(row[part])))].sort((a, b) => a.localeCompare(b, undefined, { numeric: true }));
  const labels = [...new Set(rows.map((row) => String(row[by])))];
  return {
    keys,
    stacks: labels.map((label) => ({
      label,
      parts: rows.filter((row) => String(row[by]) === label)
        .map((row) => ({ key: String(row[part]), value: numberOf(row, value) })),
    })),
  };
};

function DynamicsTab({ run, overview }: { run: number; overview: Overview }) {
  const { t } = useI18n();
  const [tables] = useTables(run, overview, "dynamics");
  return (
    <>
      <Note>{t("dynamicsNote")}</Note>
      <Async value={tables}>{(found) => {
        const composition = found.cohort_composition && stacksOf(found.cohort_composition.rows, "cohort", "segment", "share_pct");
        return (
          <>
            <div className="columns">
              {composition && (
                <StackedBars title={t("cohortComposition")} subtitle={t("cohortCompositionSub")}
                             stacks={composition.stacks} keys={composition.keys} keyLabel={(key) => key} />
              )}
              {found.survival_signal_by_cohort && (
                <BarChart title={t("survivalSignal")} subtitle={t("survivalSignalSub")} unit=" %"
                          bars={found.survival_signal_by_cohort.rows.map((row) => ({
                            label: String(row.cohort), value: numberOf(row, "rate_pct"), hollow: row.at_term === false,
                            text: row.at_term === false && !numberOf(row, "rate_pct") ? t("notAtTerm") : undefined,
                            note: t(row.at_term === false ? "notAtTerm" : "atTerm") }))} />
              )}
            </div>
            <Tables tables={found} />
          </>
        );
      }}</Async>
    </>
  );
}

function TextTab({ run, overview }: { run: number; overview: Overview }) {
  const { t } = useI18n();
  const [tables] = useTables(run, overview, "text");
  return (
    <Async value={tables}>{(found) => {
      const byCohort = found.topics_by_cohort && stacksOf(found.topics_by_cohort.rows, "cohort", "topic", "share_pct");
      const topics = found.topic_terms
        ? [...new Set(found.topic_terms.rows.map((row) => String(row.topic)))] : [];
      return (
        <>
          <div className="columns">
            {byCohort && (
              <StackedBars title={t("topicsByCohort")} subtitle={t("topicsByCohortSub")} stacks={byCohort.stacks}
                           keys={byCohort.keys} keyLabel={(key) => `${t("topic")} ${key}`} />
            )}
            {found.topic_terms && (
              <section className="card">
                <h2>{t("topicTerms")}</h2>
                <dl className="terms">
                  {topics.map((topic) => (
                    <div key={topic}>
                      <dt>{t("topic")} {topic}</dt>
                      <dd>{found.topic_terms.rows.filter((row) => String(row.topic) === topic).slice(0, 8)
                        .map((row) => String(row.term)).join(" · ")}</dd>
                    </div>
                  ))}
                </dl>
              </section>
            )}
          </div>
          <Tables tables={found} />
        </>
      );
    }}</Async>
  );
}

// ---- findings and expert review ------------------------------------------------------

const FILTERS = ["statistical", "robustness", "interpretability", "expert"] as const;
const toneOf = (status: string): string =>
  ({ pass: "validated", accepted: "validated", amended: "validated", fail: "rejected", rejected: "rejected" }[status] ?? "candidate");

/** Why a result was not kept, when the engine says it in one of its own sentences. */
const REASONS: Record<string, "whyStability" | "whyFixed" | "whyCovariance" | "whyShare"> = {
  "another k is fixed by the study configuration": "whyFixed",
  "not the most stable candidate": "whyStability",
  "method artefact: full covariance on a space with many indicator columns": "whyCovariance",
  "method artefact: implausible share flagged by one detector": "whyShare",
};
const reasonIn = (reason: string, t: I18n["t"]): string => { const key = REASONS[reason]; return key ? t(key) : reason; };

function FindingCard({ finding, run, canReview, onChange, questions, limits }:
  { finding: Finding; run: number; canReview: boolean; onChange: () => void; questions?: Record<string, Text2>; limits?: Limit[] }) {
  const { t, tk, pick, num, lang } = useI18n();
  const [answers, setAnswers] = useState<Checklist>({});
  const effect = finding.impact;
  const items = effect ? Object.keys(questions ?? {}) : [];
  const answered = items.every((item) => answers[item]?.answer);
  const [name, setName] = useState(finding.review?.name ?? "");
  const [comment, setComment] = useState("");
  const [error, setError] = useState("");
  const reviewable = finding.status !== "artefact" && finding.status !== "not_credible" && !(finding.status === "rejected" && !finding.review);
  const decide = async (decision: string) => {
    setError("");
    try {
      await api.review(run, finding.id, decision, comment, decision === "rejected" || effect ? "" : name,
        effect ? answers : undefined);
      setComment("");
      onChange();
    } catch (caught) { setError((caught as Error).message); }
  };
  const page = useContext(Origins);
  // A picture of this result says its status, and what it must be read with.
  const origin = page && { ...page, result: { id: finding.id, status: finding.status, mention: finding.mention ? pick(finding.mention) : "" } };
  return (
    <Origins.Provider value={origin}>
    <article className="card finding" data-testid={`finding-${finding.id}`} data-status={finding.status}>
      <header className="card-head">
        <div>
          <p className="eyebrow"><code>{finding.id}</code> · {tk("kind_", finding.kind)}</p>
          {finding.name && <h3 data-testid="finding-name">{finding.name}</h3>}
        </div>
        <Badge tone={finding.status}>{tk("st_", finding.status)}</Badge>
      </header>
      <p className="statement">{pick(finding.statement.text)}</p>
      {effect && <EffectDetail finding={finding} effect={effect} />}
      {finding.simulation && <SimulationDetail finding={finding} block={finding.simulation} run={run} />}
      {finding.cost && <CostDetail block={finding.cost} />}
      {finding.document && <DocumentDetail block={finding.document} />}
      {finding.qualitative && <ThemeDetail finding={finding} block={finding.qualitative} />}
      {finding.reason && !effect && <p className="muted">{t("reason")}{t("colon")}{reasonIn(finding.reason, t)}</p>}
      <ul className="filters">
        {FILTERS.map((filter) => (
          <li key={filter}><span>{t(`filter_${filter}`)}</span>
            {filter === "expert" && !reviewable && !finding.review ? <span>{t("check_not_asked")}</span>
              : <Badge tone={toneOf(finding.filters[filter].status)}>{tk("check_", finding.filters[filter].status)}</Badge>}</li>
        ))}
      </ul>
      <details>
        <summary>{t("details")}</summary>
        <h4>{t("evidence")}</h4>
        <ul>{FILTERS.flatMap((filter) => finding.filters[filter].evidence.map((line, i) =>
          <li key={`${filter}${i}`}>{t(`filter_${filter}`)}{t("colon")}{pick(line)}</li>))}</ul>
        <h4>{t("statistics")}</h4>
        <ul className="stats">
          {finding.statistics.map((stat) => (
            <li key={stat.id}><code>{stat.id}</code> {pick(stat.label)}{stat.group ? ` (${stat.group})` : ""}: {" "}
              {stat.suppressed || stat.value === null
                ? <span className="withheld">{t("withheld")}</span>
                : <>{num(stat.value, 3)}{stat.unit ? ` ${pick(stat.unit_label)}` : ""}{stat.denominator_n ? ` · n = ${stat.denominator_n}` : ""}</>}
            </li>
          ))}
        </ul>
        {finding.limits.length > 0 && <><h4>{t("limits")}</h4>
          <ul>{finding.limits.map((id) => { const said = limits?.find((one) => one.id === id); return <li key={id}>{said ? limitIn(said, lang) : id}</li>; })}</ul></>}
      </details>
      {finding.review && (
        <p className="decision" data-testid="last-decision">
          {t("lastDecision", { decision: tk("dec_", finding.review.decision), who: finding.review.reviewer })}
          {finding.review.comment && <> — {finding.review.comment}</>}
        </p>
      )}
      {canReview && (reviewable ? (
        <details className="review" open={!finding.review}>
          <summary>{t("decision")}</summary>
          {finding.expert_questions.length > 0 && (
            <ul className="questions" aria-label={t("expertQuestions")}>
              {finding.expert_questions.map((question) => <li key={question.en}>{pick(question)}</li>)}
            </ul>
          )}
          {effect ? (
            <fieldset className="checklist" data-testid="checklist">
              <legend>{t("checklist")}</legend>
              {items.map((item) => (
                <label key={item}>{questions?.[item][lang]}
                  <select value={answers[item]?.answer ?? ""} data-testid={`check-${item}`}
                          onChange={(e) => setAnswers({ ...answers, [item]: { answer: e.target.value, comment: "" } })}>
                    <option value="">{t("choose")}</option>
                    {(["yes", "no", "not_applicable"] as const).map((a) => <option key={a} value={a}>{t(`answer_${a}`)}</option>)}
                  </select>
                </label>))}
            </fieldset>
          ) : !finding.simulation && !finding.cost && !finding.document && !finding.qualitative && (
            <label>{t("nameIt")}
              <input value={name} maxLength={80} onChange={(e) => setName(e.target.value)} data-testid="review-name" />
            </label>)}
          <label>{t("comment")}
            <textarea value={comment} maxLength={2000} rows={2} onChange={(e) => setComment(e.target.value)}
                      data-testid="review-comment" />
          </label>
          {error && <p className="error" role="alert">{error}</p>}
          <div className="actions">
            <button type="button" className="primary" data-testid="accept" disabled={(!!effect && !answered) || unassessed(finding)}
                    onClick={() => decide(name.trim() || comment.trim() ? "amended" : "accepted")}>
              {t(name.trim() || comment.trim() ? "amend" : "accept")}</button>
            <button type="button" data-testid="reject" onClick={() => decide("rejected")}>{t("reject")}</button>
          </div>
        </details>
      ) : <p className="muted">{t("notReviewable")}</p>)}
    </article>
    </Origins.Provider>
  );
}

/** A check that comes before the reviewer's is still to be made: the finding stays a candidate, and the sign-off does not wait for it. */
const unassessed = (finding: Finding): boolean =>
  (["statistical", "robustness", "interpretability"] as const).some((name) => finding.filters[name].status === "pending");

/** Checks of a result: what was measured, and whether it is satisfied. */
function Diagnostics({ rows }: { rows: Diagnostic[] }) {
  const { t, num, lang } = useI18n();
  return (
    <table className="data">
      <thead><tr><th>{t("diagnostic")}</th><th className="num">{t("value")}</th><th>{t("status")}</th></tr></thead>
      <tbody>{rows.map((d) => (
        <tr key={d.id} data-verdict={d.verdict}>
          <td>{d.label[lang]}</td><td className="num">{d.value === null ? "" : num(d.value, 3)}</td>
          <td>{d.verdict === "not_applicable"
            ? <span className="muted">{t("answer_not_applicable")}</span>
            : <Badge tone={d.verdict === "pass" ? "validated" : d.on_fail === "warning" ? "candidate" : "rejected"}>
                {t(d.verdict === "pass" ? "satisfied" : d.on_fail === "warning" ? "noticed" : "unsatisfied")}</Badge>}</td>
        </tr>))}</tbody>
    </table>
  );
}

/** What another rule would do: the two rules, who would enter and leave, and the assumptions. */
function SimulationDetail({ finding, block, run }: { finding: Finding; block: Simulation; run: number }) {
  const { t, num, lang } = useI18n();
  const [mix] = useLoad<Table>(
    () => api.table(run, `simulation_composition_${finding.questions?.[0].toLowerCase()}`), [run, finding.id]);
  const rows = mix.state === "ready" ? mix.data.rows.filter((r) => r.alternative === block.alternative.id) : [];
  const groups = (["entitled_now", "entrants", "leavers"] as const).filter((g) =>
    rows.some((r) => r.group === g && r.n !== 0));
  const lines = [...new Set(rows.map((r) => `${r.variable}\u0000${r.category}`))].map((key) => key.split("\u0000"));
  const share = (variable: string, category: string, group: string) =>
    rows.find((r) => r.variable === variable && r.category === category && r.group === group)?.share_pct;
  return (
    <div data-testid="simulation">
      <p className="muted">{t("ruleNow")}{t("colon")}<code>{block.current[lang]}</code><br />
        {t("ruleThen")}{t("colon")}<code>{block.alternative.rule[lang]}</code><br />
        {t("covers")}{t("colon")}{block.population[lang]}. {t("takeUp")}{t("colon")}{num(100 * block.take_up.value, 1)} % ({t(`take_${block.take_up.source}`)})</p>
      {mix.state === "error" && <p className="error" role="alert">{t("errorPrefix")}{t("colon")}{mix.message}</p>}
      {lines.length > 0 && (
        <table className="data" data-testid="composition">
          <caption>{t("composition")}</caption>
          <thead><tr><th>{t("characteristic")}</th>{groups.map((g) => <th key={g} className="num">{t(`group_${g}`)}</th>)}</tr></thead>
          <tbody>{lines.map(([variable, category]) => (
            <tr key={variable + category}><td>{humanise(variable)}{t("colon")}{category}</td>
              {groups.map((g) => {
                const value = share(variable, category, g);
                return <td key={g} className="num">{typeof value === "number" ? num(value, 1) : <span className="withheld">{t("withheld")}</span>}</td>;
              })}</tr>))}</tbody>
        </table>)}
      <Diagnostics rows={block.diagnostics} />
      <p><strong>{t("assumptions")}</strong></p>
      <ul>{block.assumptions.map((a) => <li key={a.en}>{a[lang]}</li>)}</ul>
    </div>
  );
}

/** A cost result: costs by year, every figure entered by hand with its source, and what is left out. */
function CostDetail({ block }: { block: Cost }) {
  const { t, num, lang } = useI18n();
  return (
    <div data-testid="cost" data-basis={block.basis}>
      {block.basis === "assumption" && <p className="banner" data-testid="scenario">{t("scenarioNote")}</p>}
      {block.years.length > 1 && (
        <BarChart title={t("costsByYear")} subtitle={t("costsNote", { currency: block.currency, year: block.base_year })} digits={0}
          bars={block.years.map((y) => ({ label: String(y.year), value: y.discounted,
            note: `${t("declaredCost")}${t("colon")}${num(y.stated, 0)}; ${t("unitsReached")}${t("colon")}${y.reached === null ? t("withheld") : num(y.reached, 0)}` }))} />)}
      <table className="data">
        <caption>{t("entered")}</caption>
        <thead><tr><th>{t("figure")}</th><th className="num">{t("value")}</th><th>{t("source")}</th></tr></thead>
        <tbody>{block.entered.map((e) => (
          <tr key={e.what.en}><td>{e.what[lang]}</td><td className="num">{e.value === null ? "" : num(e.value, 3)}</td><td>{e.source}</td></tr>))}</tbody>
      </table>
      <Diagnostics rows={block.diagnostics} />
      <p><strong>{t("assumptions")}</strong></p>
      <ul>{block.assumptions.map((a) => <li key={a.en}>{a[lang]}</li>)}</ul>
      {block.not_valued.length > 0 && <p className="muted">{t("notValued")}{t("colon")}{block.not_valued.map((n) => n[lang]).join("; ")}.</p>}
    </div>
  );
}

/** The document's own words, where they stand, and the question that was asked. The reviewer compares. */
function DocumentDetail({ block }: { block: DocumentEvidence }) {
  const { t } = useI18n();
  return (
    <div data-testid="document">
      <p className="muted">{t("askedDocuments")}{t("colon")}{block.question}</p>
      {block.sources.map((s) => (
        <figure key={`${s.passage}-${s.quote}`} className="quote">
          <blockquote>{s.quote}</blockquote>
          <figcaption>{[s.title, s.section, s.page === null ? "" : s.last_page === s.page ? `page ${s.page}` : `pages ${s.page}-${s.last_page}`].filter(Boolean).join(", ")} ({s.passage})</figcaption>
        </figure>))}
      <p className="muted">{t(block.wording === "model" ? "documentNote" : "documentWords")}</p>
    </div>
  );
}

/** A theme: what the code covers, how often each group raises it, and the agreement of the coding. */
function ThemeDetail({ finding, block }: { finding: Finding; block: Theme }) {
  const { t, num } = useI18n();
  const shares = finding.statistics.filter((s) => s.unit === "%");
  const { agreement } = block;
  return (
    <div data-testid="theme" data-code={block.code}>
      {finding.status === "not_credible" && <p className="banner" data-testid="not-credible">{t("themeNotCredible")}</p>}
      <p>{block.definition}</p>
      <table className="data">
        <caption>{t("themeShares")}</caption>
        <thead><tr><th>{t("respondents")}</th><th className="num">{t("contributionCount")}</th><th className="num">%</th></tr></thead>
        <tbody>{shares.map((s) => (
          <tr key={s.id}><td>{s.group || t("everyone")}</td>
            <td className="num">{s.suppressed ? t("withheld") : `${s.numerator_n} / ${s.denominator_n}`}</td>
            <td className="num">{s.value === null ? t("withheld") : num(s.value, 1)}</td></tr>))}</tbody>
      </table>
      <Diagnostics rows={block.diagnostics} />
      <p className="muted" data-testid="agreement">{agreement.kappa === null ? t("personMissing")
        : t("personNote", { n: agreement.contributions, who: agreement.coded_by })}{" "}
        {t("codebookNote", { by: block.codebook.approved_by, model: block.coding.model })}</p>
      <p className="muted">{t("themeNote")}</p>
    </div>
  );
}

/** What an effect must be read with: interval, design, diagnostics, assumptions. */
function EffectDetail({ finding, effect }: { finding: Finding; effect: Impact }) {
  const { t, num, lang, pick } = useI18n();
  const value = (id: string) => finding.statistics.find((s) => s.id === id)?.value ?? null;
  const estimate = value(effect.estimate);
  const [low, high] = effect.uncertainty.interval.map(value);
  const broken = finding.status === "not_credible";
  const { event_study: periods, plot, series, weights } = finding.robustness as {
    series?: { kind: "synthetic" | "projection"; start: string; points: SeriesPoint[] };
    weights?: { place: string; weight: number }[]; event_study?: EventRow[]; plot?: { cutoff: number; score: string; points: CutoffPoint[] } };
  let drawing = null;
  if (estimate !== null && low !== null && high !== null) {
    const span = Math.max(Math.abs(low), Math.abs(high), 1e-9) * 1.15;
    const x = (v: number) => 200 + (v / span) * 190;
    drawing = (
      <svg viewBox="0 0 400 54" role="img" className={broken ? "effect broken" : "effect"}
           aria-label={`${num(estimate, 3)} (${num(low, 3)}; ${num(high, 3)})`}>
        <line x1="200" x2="200" y1="4" y2="36" className="zero" />
        <line x1={x(low)} x2={x(high)} y1="20" y2="20" className="interval" strokeDasharray={broken ? "4 4" : undefined} />
        <circle cx={x(estimate)} cy="20" r="6" className="estimate" />
        {[low, high].every((v) => Math.abs(x(v) - 200) > 26) && <text x="200" y="50" textAnchor="middle">0</text>}
        <text x={x(low)} y="50" textAnchor="middle">{num(low, 2)}</text>
        <text x={x(high)} y="50" textAnchor="middle">{num(high, 2)}</text>
      </svg>);
  }
  return (
    <div data-testid="effect" data-design={effect.design.id}>
      {broken && <p className="banner" data-testid="not-credible">{t("notCredibleNote")}</p>}
      {drawing && <Picture quiet title={pick(finding.statement.text)} subtitle={t("intervalDrawing")}><div data-drawing>{drawing}</div></Picture>}
      {effect.uncertainty.inference.note && <p className="muted">{effect.uncertainty.inference.note[lang]}</p>}
      {periods && periods.length > 2 && (
        <EventStudyChart title={t("eventStudy")} subtitle={t("eventStudyNote")} rows={periods} xLabel={t("sinceEntry")} />)}
      {plot && plot.points.length > 0 && (
        <CutoffChart title={t("cutoffPlot")} subtitle={t("cutoffNote")} points={plot.points} cutoff={plot.cutoff}
                     xLabel={humanise(plot.score)} sides={[t("entitled"), t("notEntitled")]} />)}
      {series && (
        <TwoLinesChart title={t(`series_${series.kind}`)} subtitle={t("seriesNote")} points={series.points} start={series.start}
                       names={[t("observed"), t(`line_${series.kind}`)]} />)}
      {weights && (
        <details data-testid="weights"><summary>{t("weights", { n: weights.length })}</summary>
          <table className="data"><thead><tr><th>{t("place")}</th><th className="num">{t("weight")}</th></tr></thead>
            <tbody>{weights.map((w) => <tr key={w.place}><td>{w.place}</td><td className="num">{num(w.weight, 3)}</td></tr>)}</tbody>
          </table></details>)}
      <Diagnostics rows={effect.diagnostics} />
      {effect.reference_estimates.length > 0 && (
        <p className="muted">{t("forComparison")}{t("colon")}{effect.reference_estimates.map((r) => {
          const shown = value(r.estimate);
          return `${r.label[lang]} ${shown === null ? "–" : num(shown, 2)}`;
        }).join("; ")}.</p>)}
      <p><strong>{t("assumptions")}</strong></p>
      <ul>{effect.assumptions.map((a) => <li key={a.id}>{a.label[lang]}</li>)}</ul>
      {effect.sensitivity.text && <p className="muted">{effect.sensitivity.text[lang]}</p>}
      {finding.signatures && finding.signatures.needed > 1 && (
        <p className="muted">{t("signatures", { given: finding.signatures.given, needed: finding.signatures.needed })}</p>)}
    </div>
  );
}

/** The analyses proposed by the study pack: locked by the analyst, then run. */
function PlanCard({ run, me, onChange }: { run: number; me: Me; onChange: () => void }) {
  const { t, lang, date } = useI18n();
  const [plan, reload] = useLoad(() => api.plan(run), [run]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const start = async (begin: () => Promise<{ job: number }>) => {
    setBusy(true); setError("");
    try {
      const { job } = await begin();
      const done = await waitForJob(job, () => undefined);
      if (done.status !== "done") setError(done.error);
      reload(); onChange();
    } catch (caught) { setError((caught as Error).message); } finally { setBusy(false); }
  };
  return (
    <Async value={plan}>{(data) => (
      <section className="card" data-testid="plan-card" data-locked={data.lock !== null}>
        <h2>{t("planTitle")}</h2>
        {(data.lock || !can(me, "analyst")) && <ul>{data.entries.map((entry, index) => (
          <li key={index}>
            {data.questions[entry.question]?.[lang] ?? data.questions[entry.question]?.en ?? entry.question}{" — "}
            {data.methods[entry.method]?.[lang] ?? entry.method};{" "}
            {data.outcomes[entry.primary_outcome ?? ""]?.[lang] ?? entry.primary_outcome}
          </li>))}</ul>}
        {data.lock
          ? <p className="muted">{t("planLocked", { who: data.lock.by, when: date(data.lock.at) })} <code>{data.lock.hash.slice(0, 16)}</code></p>
          : <p className="muted">{can(me, "analyst") ? t("planEditHelp") : ""} {t("planHelp")}</p>}
        {data.deviations.map((d) => <p key={d.id} className="muted">{d.id}: {d.what}. {d.why}</p>)}
        {error && !data.stopped && <p className="error" role="alert">{error}</p>}
        {data.stopped && <div data-testid="plan-stopped"><p className="error" role="alert">{t("planStopped")} {data.stopped}</p>
          {can(me, "analyst") && <button type="button" disabled={busy} onClick={() => void start(() => api.continuePlan(run))}>{t(busy ? "planRunning" : "planAgain")}</button>}</div>}
        {can(me, "analyst") && !data.lock &&
          <PlanEditor run={run} proposed={data.entries} busy={busy} onLock={(body) => void start(() => api.lockPlan(run, body))} />}
        {data.lock && data.waiting.length > 0 && (
          <div data-testid="waiting">
            <p className="muted">{t("planWaiting")} {data.waiting.map((id) => data.methods[id]?.[lang] ?? id).join(", ")}.</p>
            {can(me, "analyst") && <button type="button" className="primary" disabled={busy} onClick={() => void start(() => api.continuePlan(run))}
              data-testid="continue-plan">{t(busy ? "planRunning" : "planContinue")}</button>}
          </div>)}
      </section>)}</Async>
  );
}

function FindingsTab({ run, me, onChange }: { run: number; me: Me; onChange: () => void }) {
  const { t, tk, date } = useI18n();
  const [doc, reload] = useLoad<FindingsDoc>(() => api.findings(run), [run]);
  const [filter, setFilter] = useState("all");
  const [error, setError] = useState("");
  const changed = () => { reload(); onChange(); };
  const sign = async () => {
    setError("");
    try { await api.signoff(run); changed(); } catch (caught) { setError((caught as Error).message); }
  };
  return (
    <Async value={doc}>{(data) => {
      const statuses = [...new Set(data.findings.map((finding) => finding.status))];
      const pending = data.findings.filter((finding) => finding.status === "candidate" && !unassessed(finding)).length;
      const shown = data.findings.filter((finding) => filter === "all" || finding.status === filter);
      return (
        <>
          <section className="card signoff" data-testid="signoff-panel">
            <div>
              <strong data-testid="pending">{data.signoff
                ? t("signedOffBy", { who: data.signoff.reviewer, when: date(data.signoff.at) })
                : pending > 0 ? t("awaiting", { n: pending }) : t("reviewComplete")}</strong>
              {can(me, "reviewer") && <p className="muted">{t("signOffHelp")}</p>}
              {error && <p className="error" role="alert">{error}</p>}
            </div>
            {can(me, "reviewer") && !data.signoff &&
              <button type="button" className="primary" disabled={pending > 0} onClick={sign}
                      data-testid="sign-off">{t("signOff")}</button>}
          </section>
          <div className="chips" role="group" aria-label={t("status")}>
            {["all", ...statuses].map((status) => (
              <button key={status} type="button" aria-pressed={filter === status} onClick={() => setFilter(status)}>
                {status === "all" ? t("all") : tk("st_", status)}{" "}
                <span className="count">{status === "all" ? data.findings.length
                  : data.findings.filter((finding) => finding.status === status).length}</span>
              </button>
            ))}
          </div>
          <div className="findings">
            {shown.map((finding) => (
              <FindingCard key={`${finding.id}:${finding.review?.at ?? ""}`} finding={finding} run={run}
                           canReview={can(me, "reviewer")} onChange={changed} questions={data.checklist} limits={data.limits} />
            ))}
          </div>
        </>
      );
    }}</Async>
  );
}

// ---- insights and recommendations ----------------------------------------------------

const DRAFT_TASKS = ["segment_naming", "narration", "contrast", "implications", "recommendations", "limits",
  "expert_questions"];

function DraftCard({ draft, run, canReview, onChange, followed }:
  { draft: Draft; run: number; canReview: boolean; onChange: () => void; followed?: boolean }) {
  const { t, tk } = useI18n();
  const claims = [...(draft.claims ?? []), ...(draft.question ? [draft.question] : [])];
  const cites = [...new Set([...claims, draft.aggregate_view, draft.structural_view]
    .flatMap((claim) => claim?.cites ?? []))];
  const state = draft.review.state;
  const decide = async (next: string) => { await api.reviewDraft(run, draft.id, next); onChange(); };
  const rec = draft.recommendation;
  return (
    <article className="card draft" data-testid="draft" data-state={state} lang={draft.language}>
      <header className="card-head">
        <h3>{draft.title || draft.name || (draft.segment ?? draft.limit_id ?? "")}</h3>
        <Badge tone={state === "draft" ? "candidate" : state === "rejected" ? "rejected" : "validated"}>
          {tk("", state)}</Badge>
      </header>
      {draft.segment && draft.name && <p className="eyebrow">{t("segment")} {draft.segment}</p>}
      {claims.map((claim, index) => <p key={index}>{claim.text}</p>)}
      {draft.aggregate_view && <p><strong>{t("aggregateView")}.</strong> {draft.aggregate_view.text}</p>}
      {draft.structural_view && <p><strong>{t("structuralView")}.</strong> {draft.structural_view.text}</p>}
      {draft.readings && <><h4>{t("readings")}</h4><ul>{draft.readings.map((reading) => <li key={reading}>{reading}</li>)}</ul></>}
      {rec && (
        <dl>
          <dt>{t("actor")}</dt><dd>{rec.actor}</dd>
          <dt>{t("feasibility")}</dt><dd>{rec.cost_and_legal_feasibility}</dd>
          <dt>{t("equity")}</dt><dd>{rec.equity_incidence}</dd>
          <dt>{t("robustnessOf")}</dt><dd>{rec.robustness_of_finding}</dd>
          <dt>{t("cites")}</dt><dd>{rec.rests_on.join(", ")}</dd>
        </dl>
      )}
      {rec && <p className="note">{rec.status_note}</p>}
      <p className="muted small">
        {cites.length > 0 && <>{t("cites")}{t("colon")}{cites.join(", ")} · </>}
        {draft.source === "model" ? `${t("model")} ${draft.generation.model}` : t("fallback")}
      </p>
      {followed !== undefined && (state === "accepted" || state === "edited") && (followed
        ? <p className="muted"><a href="#/recommendations">{t("followed")}</a></p>
        : <div className="actions"><button type="button" data-testid="follow" onClick={async () => {
            await api.follow(run, { draft: draft.id }); window.location.hash = "#/recommendations"; }}>{t("followUp")}</button></div>)}
      {canReview && state === "draft" && (
        <div className="actions">
          <button type="button" className="primary" data-testid="accept-draft" onClick={() => decide("accepted")}>{t("accept")}</button>
          <button type="button" data-testid="reject-draft" onClick={() => decide("rejected")}>{t("reject")}</button>
        </div>
      )}
    </article>
  );
}

function InsightsTab({ run, me }: { run: number; me: Me }) {
  const { t, tk, lang } = useI18n();
  const [drafts, reload] = useLoad(() => api.drafts(run), [run]);
  const [findings] = useLoad(() => api.findings(run), [run]);
  const [tracked] = useLoad(api.recommendations, [run]);
  const followed = new Set(tracked.state === "ready" ? tracked.data.recommendations.filter((r) => r.run === run).map((r) => r.draft) : []);
  const [tasks, setTasks] = useState<string[]>(["narration", "recommendations"]);
  const [language, setLanguage] = useState<Lang>(lang);
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState("");
  const generate = async () => {
    setError("");
    try {
      const started = await api.generate(run, tasks, language);
      const final = await waitForJob(started.job, setJob);
      if (final.status === "failed") setError(final.error);
    } catch (caught) { setError((caught as Error).message); }
    setJob(null);
    reload();
  };
  const toggle = (task: string) =>
    setTasks((current) => current.includes(task) ? current.filter((x) => x !== task) : [...current, task]);
  return (
    <>
      <p className="banner" data-testid="draft-banner">{t(me.role === "decision_maker" ? "acceptedBanner" : "draftBanner")}</p>
      {can(me, "analyst") && (me.study_drafts ? (
        <section className="card form">
          <fieldset>
            <legend>{t("tasks")}</legend>
            <div className="checks">
              {DRAFT_TASKS.map((task) => (
                <label key={task}><input type="checkbox" checked={tasks.includes(task)} onChange={() => toggle(task)} />
                  {tk("kind_", task)}</label>
              ))}
            </div>
          </fieldset>
          <label>{t("draftLanguage")}
            <select value={language} onChange={(e) => setLanguage(e.target.value as Lang)}>
              <option value="en">English</option><option value="fr">Français</option>
            </select>
          </label>
          {error && <p className="error" role="alert">{error}</p>}
          {job && <JobProgress job={job} />}
          <div className="actions">
            <button type="button" className="primary" disabled={job !== null || tasks.length === 0} onClick={generate}
                    data-testid="generate">{t(job ? "generating" : "generate")}</button>
          </div>
        </section>
      ) : <NoModel verdicts={me.model_verdicts} use="study" />)}
      {can(me, "reviewer") && findings.state === "ready" && <WriteRecommendation run={run} findings={findings.data.findings} />}
      <Async value={drafts}>{(list) => {
        if (list.length === 0) return <p className="empty" data-testid="no-drafts">{t("noDrafts")}</p>;
        const kinds = [...new Set(list.map((draft) => draft.kind))];
        return (
          <>{kinds.map((kind) => {
            const ofKind = list.filter((draft) => draft.kind === kind);
            const card = (draft: Draft) =>
              <DraftCard key={draft.id} draft={draft} run={run} canReview={can(me, "reviewer")} onChange={reload}
                         followed={kind === "recommendations" && me.role !== "decision_maker" ? followed.has(draft.id) : undefined} />;
            return (
              <section key={kind}>
                <h2>{tk("kind_", kind)}</h2>
                {kind === "recommendations" ? (
                  <div className="horizons">
                    {([1, 2, 3] as const).map((horizon) => (
                      <div key={horizon}>
                        <h3>{t(`horizon${horizon}`)}</h3>
                        {ofKind.filter((draft) => draft.recommendation?.horizon === horizon).map(card)}
                      </div>
                    ))}
                  </div>
                ) : <div className="findings">{ofKind.map(card)}</div>}
              </section>
            );
          })}</>
        );
      }}</Async>
    </>
  );
}

// ---- reports and comparison ----------------------------------------------------------

/** Reports named by their language and what opens them, the language of the reader first. */
function Files({ names, base }: { names: string[]; base: string }) {
  const { t, tk, lang } = useI18n();
  const languageOf = (name: string) => /_(en|fr)\.\w+$/.exec(name)?.[1] ?? "";
  const sorted = [...names].sort((a, b) => Number(languageOf(b) === lang) - Number(languageOf(a) === lang));
  return (
    <ul className="plain reports">{sorted.map((name) => {
      const format = name.split(".").pop() ?? "";
      return (
        <li key={name} data-file={name}><span>{tk("report_in_", languageOf(name))}, {tk("format_", format)}</span>
          <a className="button" href={`${base}/${name}`} download aria-label={`${t("download")}${t("colon")}${tk("report_in_", languageOf(name))}, ${tk("format_", format)}`}>{t("download")}</a></li>);
    })}</ul>
  );
}

function ReportsTab({ run, overview }: { run: number; overview: Overview }) {
  const { t } = useI18n();
  return (
    <>
      <Note>{t("reportsNote")}</Note>
      <section className="card" data-testid="reviewed-reports">
        <h2>{t("reportsAfterReview")}</h2>
        {![...overview.reports, ...overview.reviewed_reports].some((name) => name.endsWith(".pdf")) && <p className="muted" data-testid="pdf-note">{t("pdfNote")}</p>}
        {overview.reviewed_reports.length === 0 ? <p className="muted">{t("reportsAfterReviewNone")}</p> : (
          <Files names={overview.reviewed_reports} base={`/api/runs/${run}/reviewed-reports`} />
        )}
      </section>
      {overview.reports.length > 0 && (
        <section className="card">
          <h2>{t("reportsBeforeReview")}</h2>
          <Files names={overview.reports} base={`/api/runs/${run}/reports`} />
        </section>
      )}
    </>
  );
}

function CompareTab({ run, overview }: { run: number; overview: Overview }) {
  const { t, tk, num, pick } = useI18n();
  const [studies] = useLoad(api.studies, []);
  const [other, setOther] = useState<number | null>(null);
  const [result] = useLoad(async () => {
    if (other === null) return null;
    const [a, b] = other < run ? [other, run] : [run, other];
    return api.compare(a, b);
  }, [run, other]);
  const show = (value: number | null | undefined, digits = 3) => (value === null || value === undefined ? "–" : num(value, digits));
  return (
    <>
      <Async value={studies}>{(list) => {
        const runs = (list.find((study) => study.id === overview.study_id)?.runs ?? [])
          .filter((candidate) => candidate.id !== run && candidate.status === "done");
        if (runs.length === 0) return <p className="empty">{t("compareNone")}</p>;
        return (
          <label className="inline">{t("compareWith")}
            <select value={other ?? ""} onChange={(e) => setOther(e.target.value ? Number(e.target.value) : null)}
                    data-testid="compare-select">
              <option value="">–</option>
              {runs.map((candidate) => <option key={candidate.id} value={candidate.id}>{t("run")} {candidate.id}</option>)}
            </select>
          </label>
        );
      }}</Async>
      <Async value={result}>{(data) => data === null ? null : (
        <div data-testid="comparison">
          <section className="card">
            <div className="table-wrap">
              <table>
                <thead><tr><th /><th>{t("earlier")}</th><th>{t("later")}</th></tr></thead>
                <tbody>
                  <tr><th scope="row">{t("run")}</th><td><code>{data.a.run_id}</code></td><td><code>{data.b.run_id}</code></td></tr>
                  <tr><th scope="row">{t("units")}</th><td className="num">{show(data.a.units, 0)}</td><td className="num">{show(data.b.units, 0)}</td></tr>
                  <tr><th scope="row">{t("segments")}</th><td className="num">{show(data.a.k, 0)}</td><td className="num">{show(data.b.k, 0)}</td></tr>
                  <tr><th scope="row">{t("stability")}</th><td className="num">{show(data.a.stability)}</td><td className="num">{show(data.b.stability)}</td></tr>
                  <tr><th scope="row">{t("silhouette")}</th><td className="num">{show(data.a.silhouette)}</td><td className="num">{show(data.b.silhouette)}</td></tr>
                </tbody>
              </table>
            </div>
            <p>{t("sameData")}{t("colon")}{t(data.same_data ? "yes" : "no")} · {t("samePack")}{t("colon")}{t(data.same_pack_version ? "yes" : "no")}</p>
          </section>
          <section className="card">
            <h2>{t("agreement")}</h2>
            <Note>{t("agreementNote")}</Note>
            {data.segment_agreement.available ? (
              <div className="tiles">
                <Tile label={t("commonUnits")} value={show(data.segment_agreement.common_units, 0)} />
                <Tile label={t("ari")} value={show(data.segment_agreement.ari)} />
                <Tile label={t("sameSegment")} value={show(data.segment_agreement.same_segment_share_pct, 1)} />
              </div>
            ) : <p className="muted">{t("agreementUnavailable")}{t("colon")}{pick(data.segment_agreement.reason)}</p>}
            <Note>{pick(data.note)}</Note>
          </section>
          {([["cohort_composition", data.cohort_composition], ["survival_signal", data.survival_signal],
            ["cohort_sizes", data.cohort_sizes]] as [string, Row[]][]).filter(([, rows]) => rows.length > 0)
            .map(([name, rows]) => (
              <details className="card table-card" key={name} open={name === "survival_signal"}>
                <summary><span>{tableName(name, tk)}</span></summary>
                <DataTable columns={Object.keys(rows[0])} rows={rows} />
              </details>
            ))}
        </div>
      )}</Async>
    </>
  );
}

// ---- the run page --------------------------------------------------------------------

/** Which designs the policy and the data allow. A table of rules: no effect is estimated here. */
function AdvisorTab({ run }: { run: number }) {
  const { t, tk, lang } = useI18n();
  const [advice] = useLoad(() => api.advice(run), [run]);
  const tone = { F: "validated", C: "candidate", N: "rejected" } as const;
  return (
    <Async value={advice}>{(data) => (
      <>
        <p className="banner" data-testid="advisor-note">{t("advisorNote")}</p>
        {data.intake_undeclared.length > 0 && (
          <p className="muted" data-testid="advisor-undeclared">
            {t("advisorUndeclared")}{t("colon")}{data.intake_undeclared.map((name) => tk("part_", name)).join(", ")}.
          </p>)}
        <section className="card" data-testid="advisor-designs">
          <h2>{t("advisorDesigns")}</h2>
          <table className="data">
            <thead><tr><th>{t("advisorDesign")}</th><th>{t("advisorVerdict")}</th><th>{t("advisorReason")}</th>
              <th className="num">{t("advisorSmallest")}</th></tr></thead>
            <tbody>
              {data.designs.map((item) => (
                <tr key={item.design} data-verdict={item.verdict} data-design={item.design}>
                  <td>{item.title[lang]}</td>
                  <td><Badge tone={tone[item.verdict]}>{t(`advisor_${item.verdict}`)}</Badge></td>
                  <td>
                    {item.reason[lang]}
                    {item.conditions.map((condition) => (
                      <div className="muted" key={condition.row}>{condition.text[lang]}</div>))}
                    {item.verdict === "N" && item.remedy[lang] && (
                      <div className="muted">{t("advisorRemedy")}{t("colon")}{item.remedy[lang]}</div>)}
                  </td>
                  <td className="num">
                    {item.minimum_detectable_effect?.in_standard_deviations != null
                      ? item.minimum_detectable_effect.in_standard_deviations.toLocaleString(lang) : ""}
                  </td>
                </tr>))}
            </tbody>
          </table>
          <p className="muted">{t("advisorSmallestNote")}</p>
        </section>
        {data.questions.length > 0 && (
          <section className="card" data-testid="advisor-questions">
            <h2>{t("advisorQuestions")}</h2>
            <table className="data">
              <thead><tr><th>{t("advisorQuestion")}</th><th>{t("advisorAnswer")}</th></tr></thead>
              <tbody>
                {data.questions.map((item) => (
                  <tr key={item.question} data-answerable={item.answerable}>
                    <td>{item.text[lang] ?? item.text.en ?? item.question}</td>
                    <td>{item.answerable
                      ? item.feasible.map((d) => data.designs.find((x) => x.design === d.design)?.title[lang]).join(", ")
                      : t("advisorUnanswerable")}</td>
                  </tr>))}
              </tbody>
            </table>
          </section>)}
        {data.readiness && <Readiness data={data.readiness} />}
      </>
    )}</Async>
  );
}

/** Preparation of an impact evaluation. Its own tab, under its own label: nothing here is a finding. */
/** What a study with a list of units has for an impact evaluation, and what is missing. */
function Readiness({ data }: { data: NonNullable<Advice["readiness"]> }) {
  const { t, lang } = useI18n();
  const count = (value: number | null) => (value === null ? <em className="muted">{t("withheld")}</em> : value);
  return (
    <>
      <section className="card" data-testid="readiness">
        <h2>{t("impactConditions")}</h2>
        <table className="data">
          <thead><tr><th>{t("impactCondition")}</th><th>{t("status")}</th><th>{t("impactDetail")}</th></tr></thead>
          <tbody>{data.conditions.map((item) => (
            <tr key={item.id} data-status={item.status}>
              <td>{item.label[lang]}</td>
              <td><Badge tone={item.status === "met" ? "ok" : item.status === "partial" ? "warn" : "muted"}>
                {t(`impact_${item.status}`)}</Badge></td>
              <td>{item.detail[lang]}</td>
            </tr>))}</tbody>
        </table>
        {data.pool && <p className="muted">{t("impactPool")}{t("colon")}{data.pool[lang]}.</p>}
      </section>
      {data.calendar.length > 0 && (
        <section className="card" data-testid="readiness-calendar">
          <h2>{t("impactCalendar")}</h2>
          <table className="data">
            <thead><tr><th>{t("cohort")}</th><th className="num">{t("impactParticipants")}</th>
              <th className="num">{t("impactComparison")}</th><th className="num">{t("impactObservedP")}</th>
              <th className="num">{t("impactObservedC")}</th><th>{t("impactWindow")}</th></tr></thead>
            <tbody>{data.calendar.map((row) => (
              <tr key={row.cohort}><td>{row.cohort}</td><td className="num">{count(row.participants)}</td>
                <td className="num">{count(row.comparison)}</td>
                <td className="num">{count(row.outcome_observed_participants)}</td>
                <td className="num">{count(row.outcome_observed_comparison)}</td>
                <td>{t(`impact_${row.window}`)}</td></tr>))}
            </tbody>
          </table>
        </section>)}
    </>
  );
}

/** While the analyses of the plan run, the page asks where they are, and is read again once they end. It asks the list
 * of studies: opening the run is written in the audit log, and waiting is not opening. */
function Follow({ run, again }: { run: number; again: () => void }) {
  useEffect(() => {
    const timer = setInterval(() => {
      api.studies().then((studies) => {
        if (studies.flatMap((study) => study.runs).find((one) => one.id === run)?.stage?.next !== "wait") again();
      }).catch(() => undefined);
    }, 3000);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [run]);
  return null;
}

export function RunView({ me: account, run, tab }: { me: Me; run: number; tab: string }) {
  const { t, pick } = useI18n();
  const [overview, reload] = useLoad(() => api.run(run), [run]);
  return (
    <Async value={overview}>{(data) => {
      // On a received study, a person who evaluates alone is a reviewer and nothing else.
      const me: Me = data.received ? { ...account, role: "reviewer", roles: ["reviewer"], received: true } : account;
      const tabs = tabsFor(me, data);
      // A decision-maker opens a study on what it says, question by question.
      const first = me.role === "decision_maker" && tabs.includes("questions") ? "questions" : "overview";
      const current = (tabs.includes(tab as Tab) ? tab : first) as Tab;
      const origin = { run, source: `${data.study.title}, ${t("run").toLowerCase()} ${data.id}`, reviewed: data.signoff ? data.signoff.reviewer : null };
      return (
        <Origins.Provider value={origin}>
          <div className="page-head">
            <div>
              <p className="eyebrow"><a href="#/">{t("studies")}</a>{!data.study.title.startsWith(pick(data.study.pack)) && <> / {pick(data.study.pack)}</>}</p>
              <h1>{data.study.title} · {t("run")} {data.id}</h1>
            </div>
            <Badge tone={data.signed_off ? "validated" : "candidate"}>{t(data.signed_off ? "signedOff" : "notSignedOff")}</Badge>
          </div>
          <div className="study"><StudyMenu tabs={tabs} current={current} run={run} me={me} stage={data.stage} />
          <div className="content">
          <h2 className="unseen">{t(`tab_${current}`)}</h2>
          {data.same_person && <p className="banner" data-testid="same-person">{t(
            data.same_person.findings.length === data.same_person.accepted ? "samePersonAll" : "samePersonSome",
            { name: data.same_person.people.join(", "), n: data.same_person.findings.length, total: data.same_person.accepted })}
            {tabs.includes("exchange") && current !== "exchange" && !data.received && <> <a href={`#/runs/${run}/exchange`} data-testid="to-exchange">{t("askColleague")}</a></>}</p>}
          {data.elsewhere.map((other) => <p key={other.code + other.name} className="note" data-testid="elsewhere">{t("elsewhere", { name: other.name, code: other.code, n: other.results })}</p>)}
          {data.received && current !== "exchange" && <p className="note" data-testid="received">{t("receivedNote")} <a href={`#/runs/${run}/exchange`}>{t("toAnswer")}</a></p>}
          {current === "exchange" && <ExchangeTab run={run} me={me} onChange={reload} />}
          {data.stage?.next === "wait" && <Follow run={run} again={reload} />}
          {current === "overview" && <OverviewTab key={data.stage?.next} run={run} overview={data} />}
          {current === "questions" && <QuestionsTab run={run} me={me} />}
          {current === "policy" && <PolicyTab run={run} me={me} />}
          {current === "quality" && <QualityTab run={run} overview={data} />}
          {current === "structure" && <StructureTab run={run} overview={data} />}
          {current === "atypical" && <AtypicalTab run={run} overview={data} />}
          {current === "dynamics" && <DynamicsTab run={run} overview={data} />}
          {current === "text" && <TextTab run={run} overview={data} />}
          {current === "findings" && <FindingsTab run={run} me={me} onChange={reload} />}
          {current === "insights" && <InsightsTab run={run} me={me} />}
          {current === "reports" && <ReportsTab run={run} overview={data} />}
          {current === "compare" && <CompareTab run={run} overview={data} />}
          {current === "advisor" && <AdvisorTab run={run} />}
          {current === "plan" && <><PlanCard run={run} me={me} onChange={reload} /><SinceProtocolCard run={run} /></>}
          {current === "library" && <LibraryTab run={run} me={me} onChange={reload} />}
          {current === "voices" && <VoicesTab run={run} me={me} onChange={reload} />}
          {current === "linkage" && <LinkageTab run={run} />}
          </div></div>
        </Origins.Provider>
      );
    }}</Async>
  );
}
