import { useState, type FormEvent } from "react";
import { api, can, waitForJob, type Job, type Me, type RunInfo, type Study } from "./api";
import { OpenReview } from "./Exchange";
import { useI18n } from "./i18n";
import { Demonstration } from "./Personal";
import { newVersion } from "./Planning";
import { Async, Badge, useLoad } from "./ui";

function NewStudy({ onDone }: { onDone: () => void }) {
  const { t, pick } = useI18n();
  const [packs] = useLoad(api.packs, []);
  const [title, setTitle] = useState("");
  const [pack, setPack] = useState("");
  const [dataDir, setDataDir] = useState("");
  const [error, setError] = useState("");
  const submit = async (event: FormEvent, fallback: string) => {
    event.preventDefault();
    try {
      await api.createStudy(title, pack || fallback, dataDir);
      onDone();
    } catch (caught) { setError((caught as Error).message); }
  };
  return (
    <Async value={packs}>{(list) => (
      <form className="card form" onSubmit={(e) => submit(e, list[0]?.id ?? "")} data-testid="new-study">
        <h2>{t("fromPack")}</h2>
        <label>{t("title")}
          <input name="title" value={title} required maxLength={200} onChange={(e) => setTitle(e.target.value)} />
        </label>
        <label>{t("studyPack")}
          <select name="pack" value={pack || list[0]?.id} onChange={(e) => setPack(e.target.value)}>
            {list.map((p) => <option key={p.id} value={p.id}>{pick(p.title)} · {p.version}</option>)}
          </select>
        </label>
        <label>{t("dataDirectory")}
          <input name="data_dir" value={dataDir} required onChange={(e) => setDataDir(e.target.value)} dir="ltr" />
          <small>{t("dataDirectoryHelp")}</small>
        </label>
        {error && <p className="error" role="alert">{t("errorPrefix")}{t("colon")}{error}</p>}
        <div className="actions">
          <button type="submit" className="primary">{t("create")}</button>
          <button type="button" onClick={onDone}>{t("cancel")}</button>
        </div>
      </form>
    )}</Async>
  );
}

/** Where a run stands: the page to open next, or who it waits for. */
function Standing({ run, me }: { run: RunInfo; me: Me }) {
  const { t, tk } = useI18n();
  if (run.status !== "done") return <Badge tone={run.status}>{tk("", run.status)}</Badge>;
  const signed = <Badge tone={run.signed_off ? "validated" : "candidate"}>{t(run.signed_off ? "signedOff" : "notSignedOff")}</Badge>;
  const stage = run.stage;
  if (!stage || stage.next === "" || stage.signed) return signed;
  const words = t(`next_${stage.next}`, { n: stage.pending });
  return <span className="standing">{stage.role === "" || can(me, stage.role) ? <a href={`#/runs/${run.id}/${stage.page}`} data-testid="run-next">{words}</a>
    : <>{words} <span className="muted small">{t("nextBy", { who: tk("role_", stage.role).toLowerCase() })}</span></>}</span>;
}

function RunRow({ run, me }: { run: RunInfo; me: Me }) {
  const { t, date, num } = useI18n();
  const done = run.status === "done";
  return (
    <tr data-testid={`run-${run.id}`}>
      <td>{done ? <a href={`#/runs/${run.id}`}>{t("run")} {run.id}</a> : <>{t("run")} {run.id}</>}</td>
      <td><Standing run={run} me={me} /></td>
      <td className="num">{run.summary.units ? num(run.summary.units) : "–"}</td>
      <td className="num">{!run.summary.units ? "–" : run.summary.structure_retained === false ? t("noStableStructure") : run.summary.k ?? "–"}</td>
      <td className="num">{run.findings || "–"}</td>
      <td>{run.created_by} · {date(run.created_at)}</td>
    </tr>
  );
}

function StudyCard({ study, me, reload }: { study: Study; me: Me; reload: () => void }) {
  const { t, tk, pick } = useI18n();
  const [seed, setSeed] = useState("");
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState("");
  const start = async () => {
    setError("");
    try {
      const started = await api.startRun(study.id, seed === "" ? null : Number(seed));
      const final = await waitForJob(started.job, setJob);
      if (final.status === "failed") setError(final.error);
      setJob(null);
      reload();
    } catch (caught) { setError((caught as Error).message); setJob(null); }
  };
  return (
    <section className="card" data-testid={`study-${study.id}`}>
      <header className="card-head">
        <div><h2>{study.title}</h2><p className="muted">{!study.title.startsWith(pick(study.policy)) && <>{pick(study.policy) || study.pack} · </>}{study.received ? t("receivedFrom", { who: study.received.by, n: study.received.round }) : study.created_by}</p></div>
        {can(me, "analyst") && !study.received && (
          <div className="actions">
            <details className="option"><summary>{t("options")}</summary>
              <input aria-label={t("seed")} placeholder={t("seed")} inputMode="numeric" value={seed} size={16}
                     onChange={(e) => setSeed(e.target.value.replace(/\D/g, ""))} /></details>
            <button type="button" className={study.runs.length === 0 ? "primary" : ""} disabled={job !== null} onClick={start}
                    data-testid="start-run">{t("startRun")}</button>
          </div>
        )}
      </header>
      {job && <p className="progress" role="status" data-testid="job-progress">
        <span className="spinner" aria-hidden="true" />{tk("step_", job.step)}…</p>}
      {error && <p className="error" role="alert">{t("runFailed")}{t("colon")}{error}</p>}
      {study.runs.length > 0 && (
        <div className="table-wrap">
          <table>
            <thead><tr><th>{t("run")}</th><th>{t("standing")}</th><th className="num">{t("units")}</th><th className="num">{t("segments")}</th>
              <th className="num">{t("findings")}</th><th>{t("createdBy")}</th></tr></thead>
            <tbody>{study.runs.map((run) => <RunRow key={run.id} run={run} me={me} />)}</tbody>
          </table>
        </div>
      )}
    </section>
  );
}

/** Open a study to declare step by step. */
function GuidedStudy() {
  const { t } = useI18n();
  const [title, setTitle] = useState("");
  const [planning, setPlanning] = useState(false);
  const [error, setError] = useState("");
  const open = async (event: FormEvent) => {
    event.preventDefault();
    try {
      const { id } = await api.openDraft(title);
      if (planning) await api.saveDraft(id, { planning: { versions: [newVersion("V1")], retained: "", calendar: [], protection: {}, ethics: {} } });
      window.location.hash = `#/drafts/${id}`;
    } catch (caught) { setError((caught as Error).message); }
  };
  return (
    <form className="card form" onSubmit={open} data-testid="guided-study">
      <h2>{t("guided")}</h2><p className="muted">{t("guidedHelp")}</p>
      <label>{t("title")}<input name="title" value={title} required maxLength={200} onChange={(e) => setTitle(e.target.value)} /></label>
      <fieldset><legend>{t("guidedMode")}</legend>
        <label className="inline"><input type="radio" name="mode" checked={!planning} onChange={() => setPlanning(false)} />{t("haveData")}</label>
        <label className="inline"><input type="radio" name="mode" checked={planning} data-testid="plan-first" onChange={() => setPlanning(true)} />{t("planFirst")}</label></fieldset>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="actions"><button type="submit" className="primary">{t("continue")}</button></div>
    </form>
  );
}

/** Studies that are being declared, until they are created. */
function Drafts() {
  const { t, date } = useI18n();
  const [drafts, reload] = useLoad(api.studyDrafts, []);
  const all = drafts.state === "ready" ? drafts.data : [];
  const open = all.filter((draft) => draft.study === null), created = all.filter((draft) => draft.study !== null);
  if (all.length === 0) return null;
  return (
    <section className="card" data-testid="drafts"><h2>{t("beingPrepared")}</h2>
      {open.length > 0 && <div className="table-wrap"><table><tbody>{open.map((draft) => (
        <tr key={draft.id}><td><a href={`#/drafts/${draft.id}`}>{draft.title}</a>{draft.planning && <> <Badge tone="neutral">{t("planned_draft")}</Badge></>}</td>
          <td className="muted">{draft.created_by} · {date(draft.updated_at.includes("+") ? draft.updated_at : `${draft.updated_at}Z`)}</td>
          <td><button type="button" onClick={() => { void api.dropDraft(draft.id).then(reload); }}>{t("delete")}</button></td></tr>))}</tbody></table></div>}
      {created.length > 0 && <details data-testid="created"><summary>{t("alreadyCreated", { n: created.length })}</summary>
        <p className="muted">{t("createdHelp")}</p>
        <ul className="plain">{created.map((draft) => <li key={draft.id}><a href={`#/drafts/${draft.id}`}>{draft.title}</a></li>)}</ul></details>}
    </section>
  );
}

export function Studies({ me }: { me: Me }) {
  const { t } = useI18n();
  const [studies, reload] = useLoad(api.studies, []);
  const [creating, setCreating] = useState(false);
  const request = me.personal && can(me, "reviewer") ? <OpenReview /> : null;
  return (
    <>
      <div className="page-head">
        <h1>{t("studies")}</h1>
        {can(me, "analyst") && !creating &&
          <button type="button" className="primary" onClick={() => setCreating(true)} data-testid="new-study-button">{t("newStudy")}</button>}
      </div>
      {creating && <div className="horizons"><GuidedStudy /><NewStudy onDone={() => { setCreating(false); reload(); }} /></div>}
      {can(me, "analyst") && <Drafts />}
      <Async value={studies}>{(list) => list.length === 0
        ? <>{me.role === "evaluator" && <Demonstration onDone={reload} />}
            {request}
            <p className="empty" data-testid="no-studies">{t(me.role === "decision_maker" ? "noStudiesDecider" : "noStudies")}</p></>
        : <>{request}{list.map((study) => <StudyCard key={study.id} study={study} me={me} reload={reload} />)}</>}
      </Async>
    </>
  );
}
