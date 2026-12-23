// What the study says on each evaluation question, and the policy as the evaluators declared it.
import { useState } from "react";
import { api, type Answer, type Me, type PolicyIntake, type Reading, type Theory } from "./api";
import { TheoryChart } from "./charts";
import { useI18n } from "./i18n";
import { ReadingText } from "./Readings";
import { Async, Badge, Progress, useJob, useLoad } from "./ui";

const TONE: Record<Answer["state"], string> = {
  answered: "validated", awaiting: "candidate", not_credible: "rejected", not_retained: "rejected",
  unanswerable: "rejected", no_method: "rejected", pending_method: "candidate", can_be_run: "candidate",
  planned: "candidate", not_planned: "candidate" };

function AnswerCard({ answer, run, me, reading, onChange }:
  { answer: Answer; run: number; me: Me; reading?: Reading; onChange: () => void }) {
  const { t, tk, pick } = useI18n();
  const shown = answer.findings.filter((finding) => finding.named);
  const described = answer.findings.length - shown.length;
  return (
    <article className="card question" data-testid="question" data-question={answer.question} data-state={answer.state}>
      <header className="card-head">
        <div><p className="eyebrow">{answer.question} · {tk("crit_", answer.criterion)}</p><h2>{pick(answer.text)}</h2></div>
        <Badge tone={TONE[answer.state]}>{t(`state_${answer.state}`)}</Badge>
      </header>
      {reading && <ReadingText reading={reading} run={run} me={me} onChange={onChange} />}
      {shown.length > 0 && (
        <details open={me.role !== "decision_maker"}>
          <summary>{t("resultsInDetail")} ({shown.length})</summary>
          {shown.map((finding) => (
            <div key={finding.id} className={`answer answer-${finding.status}`} data-testid="answer" data-status={finding.status}>
              <p>{pick(finding.statement)}</p>
              <p className="muted small"><a href={`#/runs/${run}/findings`}>{finding.id}</a> · {tk("st_", finding.status)}</p>
            </div>))}
        </details>)}
      {answer.described && described > 0 && <p>{t("describedBy", { n: described })}</p>}
      {(answer.outcomes.length > 0 || answer.planned.length > 0 || answer.possible.length > 0 || answer.blocked.length > 0) && (
        <details data-testid="handled">
          <summary>{t("howHandled")}</summary>
          <dl>
            {answer.outcomes.length > 0 && <><dt>{t("outcomeLabel")}</dt>
              <dd>{answer.outcomes.map((o) => `${pick(o.label)}${o.unit ? ` (${o.unit})` : ""}, ${t(`role_${o.role}`)}`).join("; ")}</dd></>}
            {answer.planned.length > 0 && <><dt>{t("designUsed")}</dt><dd>{answer.planned.map((m) => pick(m.title)).join("; ")}</dd></>}
            {answer.possible.map((design) => (
              <div key={design.design}><dt>{pick(design.title)}: {t(`advisor_${design.verdict}`)}</dt>
                <dd>{[pick(design.reason), ...design.conditions.map((c) => pick(c.text))].join(" ")}</dd></div>))}
            {answer.possible.length === 0 && answer.blocked.map((design) => (
              <div key={design.design} data-testid="blocked"><dt>{pick(design.title)}: {t("advisor_N")}</dt>
                <dd>{pick(design.reason)}{pick(design.remedy) && <> <strong>{t("wouldAllow")}</strong> {pick(design.remedy)}</>}</dd></div>))}
          </dl>
        </details>)}
    </article>
  );
}

/** The local model words the texts, one short request by question; nothing is shown before a reviewer accepts it. */
function AskModel({ run, waiting, onDone }: { run: number; waiting: boolean; onDone: () => void }) {
  const { t, lang } = useI18n();
  const [mayWait, setMayWait] = useState(false);
  const [job, error, start] = useJob(onDone);
  return (
    <section className="card" data-testid="ask-model">
      <p>{t("askModelNote")}</p>
      {waiting && <label className="check"><input type="checkbox" checked={mayWait} onChange={(e) => setMayWait(e.target.checked)} />{t("alsoWaiting")}</label>}
      <Progress job={job} error={error} />
      <div className="actions"><button type="button" disabled={job !== null} data-testid="draft-readings"
        onClick={() => void start(() => api.draftReadings(run, lang, null, mayWait))}>{t("askModel")}</button></div>
    </section>
  );
}

export function QuestionsTab({ run, me }: { run: number; me: Me }) {
  const { t, lang } = useI18n();
  const [value] = useLoad(() => api.questions(run), [run]);
  const [texts, reload] = useLoad(() => api.readings(run, lang), [run, lang]);
  const readings = texts.state === "ready" ? texts.data.readings : {};
  return (
    <Async value={value}>{(data) => {
      const open = data.questions.filter((q) => q.state === "unanswerable" || q.state === "no_method");
      return (
        <>
          <p className="note">{t(me.role === "decision_maker" ? "questionsNoteDecider" : "questionsNote")}</p>
          {me.role !== "decision_maker" && texts.state === "ready" && texts.data.model &&
            data.questions.some((q) => q.state === "answered" || (q.described && q.state === "awaiting")) &&
            <AskModel run={run} waiting={data.questions.some((q) => q.described && q.state === "awaiting")} onDone={reload} />}
          {data.questions.map((answer) => <AnswerCard key={answer.question} answer={answer} run={run} me={me}
                                                      reading={readings[answer.question]} onChange={reload} />)}
          <p className="muted" data-testid="unanswered">{open.length === 0 ? t("allAnswerable")
            : t("unanswered", { n: open.length, list: open.map((q) => q.question).join(", ") })}</p>
        </>
      );
    }}</Async>
  );
}

function Intake({ policy }: { policy: PolicyIntake }) {
  const { t, tk, pick, day } = useI18n();
  const rows: [string, string][] = [
    [t("policyKind"), policy.kind === "undeclared" ? "" : tk("policy_", policy.kind)],
    [t("policyCovers"), policy.applies_to ? pick(policy.applies_to.eligibility.text) || pick(policy.applies_to.entity.label ?? {}) : ""],
    [t("announced"), day(policy.timing.announced)], [t("startDate"), day(policy.timing.start)],
    [t("endDate"), day(policy.timing.end)],
    [t("policyPhases"), policy.timing.phases.map((p) => `${day(p.start)}${pick(p.covers) ? ` (${pick(p.covers)})` : ""}`).join("; ")],
    [t("assignment"), policy.assignment.mechanism === "undeclared" ? "" : tk("assigned_", policy.assignment.mechanism)],
    [t("objectives"), policy.objectives.map((o) => pick(o.text)).join("; ")],
    [t("expected"), policy.intended_outcomes.map((o) => pick(o.text)).join("; ")],
    [t("otherEvents"), policy.concurrent_events.map((e) => `${day(e.date)}: ${pick(e.text)}`).join("; ")],
    [t("jurisdiction"), policy.jurisdiction ?? ""]];
  const missing = rows.filter(([, value], index) => !value && [0, 1, 3, 6, 7].includes(index)).map(([label]) => label);
  return (
    <section className="card" data-testid="intake">
      <h2>{pick(policy.title) || t("tab_policy")}</h2>
      {pick(policy.summary) && <p>{pick(policy.summary)}</p>}
      <dl>{rows.filter(([, value]) => value).map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
      {missing.length > 0 && <p className="muted">{t("undeclared")}: {missing.join(", ")}.</p>}
    </section>
  );
}

function TheoryCard({ theory }: { theory: Theory }) {
  const { t, pick } = useI18n();
  const said = Object.fromEntries(theory.nodes.map((node) => [node.id, pick(node.text)]));
  return (
    <section className="card" data-testid="theory">
      <TheoryChart title={t("theoryOfChange")} subtitle={t("theoryNote")} theory={theory} />
      <div className="table-wrap">
        <table>
          <thead><tr><th>{t("fromNode")}</th><th>{t("leadsTo")}</th><th>{t("assumption")}</th></tr></thead>
          <tbody>{theory.links.map((link) => (
            <tr key={`${link.source}-${link.target}`}><td>{link.source}. {said[link.source]}</td>
              <td>{link.target}. {said[link.target]}</td>
              <td>{pick(link.assumption) || <span className="muted">–</span>}</td></tr>))}</tbody>
        </table>
      </div>
      {theory.external_factors.length > 0 && <><h3>{t("externalFactors")}</h3>
        <ul>{theory.external_factors.map((factor, index) => <li key={index}>{pick(factor.text)}</li>)}</ul></>}
    </section>
  );
}

export function PolicyTab({ run }: { run: number }) {
  const [value] = useLoad(() => api.questions(run), [run]);
  return (
    <Async value={value}>{(data) => (
      <><Intake policy={data.policy} />{data.theory.nodes.length > 0 && <TheoryCard theory={data.theory} />}</>
    )}</Async>
  );
}
