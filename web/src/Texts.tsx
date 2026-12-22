// Documents, contributions, and the names that matched nothing: the work of the analyst on the texts of a run.
import { useState, type FormEvent } from "react";
import { api, waitForJob, type Answered, type Code, type Job, type Lang, type LibraryState, type Me, type VoicesState } from "./api";
import { useI18n } from "./i18n";
import { Async, Badge, useLoad } from "./ui";

/** Start a job and follow it. Returns what to show while it runs, its error, and the starter. */
function useJob(done: () => void): [Job | null, string, (start: () => Promise<{ job: number }>) => Promise<void>, (e: string) => void] {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState("");
  const run = async (start: () => Promise<{ job: number }>) => {
    setError("");
    try {
      const final = await waitForJob((await start()).job, setJob);
      if (final.status === "failed") setError(final.error);
    } catch (caught) { setError((caught as Error).message); }
    setJob(null);
    done();
  };
  return [job, error, run, setError];
}

function Progress({ job, error }: { job: Job | null; error: string }) {
  const { tk } = useI18n();
  const [name = "", count = ""] = (job?.step ?? "").split(" ");
  return <>
    {job && <p className="progress" role="status"><span className="spinner" aria-hidden="true" />{tk("step_", name || "queued")} {count}…</p>}
    {error && <p className="error" role="alert">{error}</p>}</>;
}

// ---- documents -----------------------------------------------------------------------

function AnswerView({ answer, state, me, keep }: { answer: Answered; state: LibraryState; me: Me; keep: (id: string) => void }) {
  const { t } = useI18n();
  const place = (id: string) => {
    const passage = state.passages[id], title = state.documents.find((d) => d.id === id.split("#")[0])?.title ?? "";
    const pages = !passage?.page ? "" : passage.last_page === passage.page ? `page ${passage.page}` : `pages ${passage.page}-${passage.last_page}`;
    return [title, passage?.section, pages].filter(Boolean).join(", ");
  };
  return (
    <article className="card" data-testid="answer" data-found={answer.found}>
      <p className="eyebrow">{answer.id}{answer.question_id && ` · ${answer.question_id}`}</p>
      <h3>{answer.question}</h3>
      {!answer.found && <><p><strong>{answer.text}</strong> <span className="muted">{answer.reason}</span></p>
        {answer.nearest.length > 0 && <details><summary>{t("nearestPassages")}</summary>
          {answer.nearest.map((near) => <figure key={near.passage} className="quote"><blockquote>{state.passages[near.passage]?.text.slice(0, 600)}</blockquote>
            <figcaption>{place(near.passage)}</figcaption></figure>)}</details>}</>}
      {answer.claims.map((claim, index) => (
        <div key={index}><p>{claim.text || <span className="muted">{t("inTheirWords")}</span>}</p>
          {claim.sources.map((source) => (
            <figure key={source.quote} className="quote"><blockquote>{source.quote}</blockquote><figcaption>{place(source.passage)}</figcaption>
              <details><summary>{t("wholePassage")}</summary><p>{state.passages[source.passage]?.text}</p></details></figure>))}</div>))}
      {answer.found && (answer.kept ? <p className="muted">{t("answerKept")}</p>
        : me.role === "analyst" && <button type="button" data-testid="keep" onClick={() => keep(answer.id)}>{t("keepAnswer")}</button>)}
    </article>
  );
}

export function LibraryTab({ run, me, onChange }: { run: number; me: Me; onChange: () => void }) {
  const { t, lang, pick } = useI18n();
  const [state, reload] = useLoad(() => api.library(run), [run]);
  const [plan] = useLoad(() => api.questions(run), [run]);
  const [question, setQuestion] = useState("");
  const [serves, setServes] = useState("");
  const [job, error, start, setError] = useJob(() => { reload(); onChange(); });
  const upload = async (file: File | undefined) => {
    if (!file) return;
    setError("");
    try { await api.addDocument(run, file); reload(); onChange(); } catch (caught) { setError((caught as Error).message); }
  };
  const ask = async (event: FormEvent) => {
    event.preventDefault();
    await start(() => api.askLibrary(run, { question, question_id: serves, language: lang }));
    setQuestion("");
  };
  return (
    <Async value={state}>{(data) => (
      <>
        <section className="card" data-testid="documents">
          <h2>{t("documents")}</h2>
          {data.documents.length === 0 ? <p className="muted">{t("noDocuments")}</p> : (
            <div className="table-wrap"><table><thead><tr><th>{t("title")}</th><th>{t("format")}</th><th className="num">{t("passages")}</th><th /></tr></thead>
              <tbody>{data.documents.map((d) => (
                <tr key={d.id}><td>{d.id}. {d.title}</td><td>{d.kind}</td><td className="num">{d.passages}</td>
                  <td className="muted">{d.unread_pages > 0 && t("unreadPages", { n: d.unread_pages })} {d.withheld_passages > 0 && t("heldPassages", { n: d.withheld_passages })}</td></tr>))}</tbody></table></div>)}
          {me.role === "analyst" && <label>{t("addDocument")}
            <input type="file" accept=".pdf,.docx,.html,.htm,.txt" data-testid="add-document" onChange={(e) => { void upload(e.target.files?.[0]); e.target.value = ""; }} />
            <small>{t("documentWarning")}</small></label>}
        </section>
        {data.llm ? (
          <form className="card form" onSubmit={ask} data-testid="ask">
            <h2>{t("askTheDocuments")}</h2>
            <label>{t("yourQuestion")}<input name="question" value={question} required minLength={3} maxLength={600} onChange={(e) => setQuestion(e.target.value)} /></label>
            {plan.state === "ready" && plan.data.questions.length > 0 && <label>{t("servesQuestion")}
              <select value={serves} onChange={(e) => setServes(e.target.value)}><option value="">{t("noneChosen")}</option>
                {plan.data.questions.map((q) => <option key={q.question} value={q.question}>{q.question}. {pick(q.text)}</option>)}</select></label>}
            <div className="actions"><button type="submit" className="primary" disabled={job !== null || data.documents.length === 0}>{t("ask")}</button></div>
          </form>) : <p className="note">{t("noLlm")}</p>}
        <Progress job={job} error={error} />
        {[...data.answers].reverse().map((answer) => <AnswerView key={answer.id} answer={answer} state={data} me={me}
          keep={(id) => void start(() => api.keepAnswer(run, id))} />)}
      </>)}</Async>
  );
}

// ---- contributions -------------------------------------------------------------------

const EMPTY: Code = { id: "", label: { en: "" }, definition: "", include: "", exclude: "", examples: [] };

function CodebookEditor({ start, run, onDone }: { start: Code[]; run: number; onDone: () => void }) {
  const { t } = useI18n();
  const [codes, setCodes] = useState<Code[]>(start.length ? start : [EMPTY]);
  const [error, setError] = useState("");
  const change = (index: number, patch: Partial<Code>) => setCodes(codes.map((code, i) => (i === index ? { ...code, ...patch } : code)));
  const approve = async () => {
    setError("");
    try { await api.approveCodebook(run, codes); onDone(); } catch (caught) { setError((caught as Error).message); }
  };
  return (
    <div data-testid="codebook-editor">
      <p className="note">{t("codebookHelp")}</p>
      {codes.map((code, index) => (
        <div key={index} className="card nested form">
          <label>{t("codeId")}<input value={code.id} maxLength={40} pattern="[a-z][a-z0-9_]*" onChange={(e) => change(index, { id: e.target.value })} /></label>
          <label>{t("codeLabel")} (EN)<input value={code.label.en} maxLength={80} onChange={(e) => change(index, { label: { ...code.label, en: e.target.value } })} /></label>
          <label>{t("codeLabel")} (FR)<input value={code.label.fr ?? ""} maxLength={80} onChange={(e) => change(index, { label: { ...code.label, fr: e.target.value } })} /></label>
          <label>{t("codeDefinition")}<textarea rows={2} value={code.definition} maxLength={600} onChange={(e) => change(index, { definition: e.target.value })} /></label>
          <label>{t("codeInclude")}<input value={code.include} maxLength={600} onChange={(e) => change(index, { include: e.target.value })} /></label>
          <label>{t("codeExclude")}<input value={code.exclude} maxLength={600} onChange={(e) => change(index, { exclude: e.target.value })} /></label>
          <button type="button" onClick={() => setCodes(codes.filter((_, i) => i !== index))}>{t("remove")}</button>
        </div>))}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="actions"><button type="button" onClick={() => setCodes([...codes, EMPTY])}>{t("addCode")}</button>
        <button type="button" className="primary" data-testid="approve-codebook" onClick={approve}>{t("approveCodebook")}</button></div>
    </div>
  );
}

/** The person codes one contribution after the other. Nothing here tells what the model gave. */
function HandCoding({ run, onDone }: { run: number; onDone: () => void }) {
  const { t, pick } = useI18n();
  const [item, reload] = useLoad(() => api.nextContribution(run), [run]);
  const [chosen, setChosen] = useState<string[]>([]);
  const save = async (id: string) => { await api.codeByHand(run, id, chosen); setChosen([]); reload(); onDone(); };
  return (
    <Async value={item}>{(data) => data.id === null ? <p className="note">{t("sampleDone")}</p> : (
      <div className="card nested" data-testid="hand-coding" data-done={data.done}>
        <p className="eyebrow">{data.done + 1} / {data.drawn}</p>
        <blockquote className="contribution">{data.text}</blockquote>
        <div className="checks">{data.codes.map((code) => (
          <label key={code.id} title={code.definition}><input type="checkbox" name={code.id} checked={chosen.includes(code.id)}
            onChange={() => setChosen(chosen.includes(code.id) ? chosen.filter((x) => x !== code.id) : [...chosen, code.id])} />{pick(code.label)}</label>))}</div>
        <div className="actions"><button type="button" className="primary" data-testid="next-contribution" onClick={() => data.id && void save(data.id)}>
          {t(chosen.length ? "saveAndNext" : "noneAndNext")}</button></div>
      </div>)}</Async>
  );
}

function ReadCode({ run, state }: { run: number; state: VoicesState }) {
  const { t, pick } = useI18n();
  const [code, setCode] = useState("");
  const [found, setFound] = useState<{ total: number; contributions: { id: string; group: string; text: string }[] } | null>(null);
  return (
    <section className="card" data-testid="read-contributions">
      <h2>{t("readContributions")}</h2><p className="muted">{t("readWarning")}</p>
      <div className="actions"><select aria-label={t("codeLabel")} value={code} onChange={(e) => { setCode(e.target.value); setFound(null); }}>
        <option value="">{t("choose")}</option>{state.codebook?.codes.map((c) => <option key={c.id} value={c.id}>{pick(c.label)}</option>)}</select>
        <button type="button" disabled={!code} onClick={async () => setFound(await api.readContributions(run, code))}>{t("open")}</button></div>
      {found && <><p className="muted">{t("contributionsShown", { n: found.contributions.length, total: found.total })}</p>
        {found.contributions.map((c) => <blockquote key={c.id} className="contribution">{c.text}<small className="muted"> {c.id}{c.group && `, ${c.group}`}</small></blockquote>)}</>}
    </section>
  );
}

export function VoicesTab({ run, me, onChange }: { run: number; me: Me; onChange: () => void }) {
  const { t, num, pick } = useI18n();
  const [state, reload] = useLoad(() => api.voices(run), [run]);
  const [editing, setEditing] = useState(false);
  const [coding, setCoding] = useState(false);
  const [written, setWritten] = useState(false);
  const [job, error, start, setError] = useJob(() => { reload(); onChange(); });
  const analyst = me.role === "analyst";
  return (
    <Async value={state}>{(data) => {
      const label = (id: string) => pick(data.codebook?.codes.find((c) => c.id === id)?.label) || id;
      return (
        <>
          <p className="note">{t("voicesNote", { n: data.contributions })}</p>
          <Progress job={job} error={error} />
          {written && <p className="note" data-testid="themes-written">{t("themesWritten")} <a href={`#/runs/${run}/findings`}>{t("tab_findings")}</a></p>}
          <section className="card" data-testid="codebook" data-proposed={data.proposal?.length ?? 0}>
            <h2>1. {t("codebook")}</h2>
            {data.codebook ? <><p className="muted">{t("codebookApproved", { who: data.codebook.approved_by, n: data.codebook.codes.length })}</p>
              <ul>{data.codebook.codes.map((c) => <li key={c.id}><strong>{pick(c.label)}</strong>. {c.definition}</li>)}</ul></> : <p className="muted">{t("noCodebook")}</p>}
            {analyst && !editing && <div className="actions">
              {data.llm && !data.codebook && <button type="button" disabled={job !== null} data-testid="propose" onClick={() => void start(() => api.proposeCodebook(run))}>{t("proposeCodebook")}</button>}
              <button type="button" disabled={job !== null} data-testid="edit-codebook" onClick={() => setEditing(true)}>{t(data.codebook ? "changeCodebook" : "writeCodebook")}</button></div>}
            {editing && <CodebookEditor run={run} start={data.codebook?.codes ?? data.proposal ?? []} onDone={() => { setEditing(false); reload(); }} />}
          </section>
          {data.codebook && <section className="card" data-testid="coding">
            <h2>2. {t("codingByModel")}</h2>
            {data.coding?.complete ? <p>{t("codingDone", { n: data.coding.coded ?? 0, model: data.coding.model ?? "" })}</p> : <p className="muted">{t("codingMissing")}</p>}
            {analyst && !data.coding?.complete && (data.llm ? <button type="button" className="primary" disabled={job !== null} data-testid="code-all"
              onClick={() => void start(() => api.codeContributions(run))}>{t("codeAll")}</button> : <p className="note">{t("noLlm")}</p>)}
          </section>}
          {data.codebook && <section className="card" data-testid="sample">
            <h2>3. {t("codingByPerson")}</h2>
            <p className="muted">{t("sampleHelp", { n: data.sample?.needed ?? 50 })}</p>
            {data.sample ? <p>{t("sampleState", { done: data.sample.done, drawn: data.sample.drawn })}</p>
              : analyst && <button type="button" data-testid="draw-sample" onClick={async () => {
                try { await api.drawSample(run); reload(); } catch (caught) { setError((caught as Error).message); } }}>{t("drawSample")}</button>}
            {analyst && data.sample && data.sample.done < data.sample.drawn && (coding ? <HandCoding run={run} onDone={reload} />
              : <button type="button" className="primary" data-testid="start-coding" onClick={() => setCoding(true)}>{t("startCoding")}</button>)}
          </section>}
          {data.agreement.length > 0 && <section className="card" data-testid="agreement-table">
            <h2>4. {t("agreementTitle")}</h2>
            <div className="table-wrap"><table><thead><tr><th>{t("codeLabel")}</th><th className="num">{t("bothCoded")}</th><th className="num">Kappa</th><th>{t("status")}</th></tr></thead>
              <tbody>{data.agreement.map((row) => (
                <tr key={row.code}><td>{label(row.code)}</td><td className="num">{row.contributions}</td><td className="num">{row.kappa === null ? "–" : num(row.kappa, 2)}</td>
                  <td><Badge tone={row.kappa === null ? "candidate" : row.kappa >= data.min_kappa ? "validated" : "rejected"}>
                    {t(row.kappa === null ? "notAssessed" : row.kappa >= data.min_kappa ? "enough" : "notEnough")}</Badge></td></tr>))}</tbody></table></div>
            {analyst && <button type="button" className="primary" disabled={job !== null} data-testid="write-themes" onClick={() => void start(() => api.writeThemes(run)).then(() => setWritten(true))}>{t("writeThemes")}</button>}
          </section>}
          {analyst && data.agreement.length > 0 && <ReadCode run={run} state={data} />}
        </>);
    }}</Async>
  );
}

// ---- names that matched nothing ------------------------------------------------------

export function LinkageTab({ run }: { run: number }) {
  const { t } = useI18n();
  const [state, reload] = useLoad(() => api.linkage(run), [run]);
  const [error, setError] = useState("");
  const decide = async (link: string, name: string, unit: string) => {
    setError("");
    try { await api.decideName(run, link, name, unit); reload(); } catch (caught) { setError((caught as Error).message); }
  };
  return (
    <Async value={state}>{(data) => (
      <section className="card" data-testid="linkage">
        <h2>{t("linkageTitle")}</h2><p className="note">{t("linkageNote")}</p>
        {error && <p className="error" role="alert">{error}</p>}
        {data.queue.length === 0 ? <p>{t("linkageEmpty")}</p> : <><div className="table-wrap"><table><thead><tr><th>{t("file")}</th><th>{t("nameNotFound")}</th><th>{t("unitRecognised")}</th></tr></thead>
          <tbody>{data.queue.map((item) => (
            <tr key={`${item.link}-${item.name}`}><td>{item.link}</td><td>{item.name}</td>
              <td><select aria-label={item.name} disabled={data.later !== null} value={item.decided ?? "?"} onChange={(e) => void decide(item.link, item.name, e.target.value)}>
                <option value="?" disabled>{t("toDecide")}</option><option value="">{t("noUnit")}</option>
                {[...new Set([...item.nearest, ...(item.decided ? [item.decided] : [])])].map((unit) => <option key={unit}>{unit}</option>)}</select></td></tr>))}</tbody></table></div>
        <p className="muted">{data.later === null ? t("linkageNext") : <>{t("linkageLater")} <a href={`#/runs/${data.later}/linkage`}>{t("run")} {data.later}</a></>}</p></>}
      </section>)}</Async>
  );
}

export type { Lang };
