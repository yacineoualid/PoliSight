// The assistant of the language model: a program of its own, which shows this page. Six steps, each can be repeated.
import { useEffect, useState } from "react";
import { setupApi, type SetupModel, type SetupState } from "./api";
import { useI18n } from "./i18n";
import { Badge } from "./ui";

const TONE: Record<string, string> = { good: "validated", close: "candidate", not: "rejected" };
const USES = ["texts", "documents", "open_answers"];

/** What the test found, by use: also shown in PoliSight, on the page about this computer. */
export function Verdicts({ verdicts }: { verdicts: Record<string, string> }) {
  const { t, tk } = useI18n();
  return (
    <table data-testid="verdicts"><tbody>{USES.filter((use) => verdicts[use]).map((use) => (
      <tr key={use} data-use={use} data-verdict={verdicts[use]}><td>{tk("use_", use)}</td>
        <td><Badge tone={TONE[verdicts[use]]}>{t(`verdict_${verdicts[use] as "good" | "close" | "not"}`)}</Badge></td></tr>))}</tbody></table>
  );
}

/** A row of the test in the language of the page: the program names them in English, with a code after the comma. */
function inWords(name: string, tk: (prefix: string, word: string) => string): string {
  const [head, ...rest] = name.split(/, (?!each )/);
  return [tk("row_", head), ...rest].join(" : ");
}

/** Beside a text of the model of this computer, when its test asks for a close reading. */
export function ReadClosely({ verdicts, use }: { verdicts?: Record<string, string>; use: string }) {
  const { t } = useI18n();
  return verdicts?.[use] === "close" ? <p className="note small" data-testid="read-closely">{t("readClosely")}</p> : null;
}

/** Why the model is not offered here: there is none, or its test on this computer failed. */
export function NoModel({ verdicts, use }: { verdicts?: Record<string, string>; use: string }) {
  const { t } = useI18n();
  const own = Object.keys(verdicts ?? {}).length > 0;
  return <p className="note" data-testid="no-model">{t(own && use === "study" ? "modelTooLight" : verdicts?.[use] === "not" ? "modelNotGood" : "noLlm")}</p>;
}

function Working({ state, stop }: { state: SetupState; stop: () => void }) {
  const { t, tk, num } = useI18n();
  const { work } = state;
  const test = work.item === "test";
  const share = work.total > 0 ? Math.min(100, (100 * work.done) / work.total) : 0;
  const left = work.speed > 0 ? Math.ceil((work.total - work.done) / work.speed / 60) : 0;
  return (
    <div role="status" data-testid="working">
      <p><strong>{tk("doing_", work.doing)}</strong> {test ? `${work.done} / ${work.total}` : work.item && `${work.item}: ${num(work.done / 1e9, 2)} / ${num(work.total / 1e9, 2)} ${t("gb")}`}
        {!test && share === 100 && <> {t("checkingFiles")}</>}
        {left > 0 && `, ${t("timeLeft", { n: left })}`}</p>
      <progress max={100} value={share} aria-label={tk("doing_", work.doing)} />
      {work.doing === "test" && <p className="muted">{t("testMinutes")}</p>}
      {work.doing !== "remove" && <div className="actions"><button type="button" onClick={stop} data-testid="stop-work">{t("stopJob")}</button></div>}
    </div>
  );
}

function Choice({ state, chosen, setChosen }: { state: SetupState; chosen: string; setChosen: (id: string) => void }) {
  const { t, num } = useI18n();
  const memory = state.computer.memory_gb;
  return (
    <section className="card" data-testid="step-computer">
      <h2>1. {t("thisComputer")}</h2>
      <dl>
        <dt>{t("memory")}</dt><dd>{memory === null ? t("unknown") : `${num((memory * 1e9) / 2 ** 30, 0)} ${t("gb")}`}</dd>
        <dt>{t("cores")}</dt><dd>{state.computer.cores}</dd>
        <dt>{t("freeDisk")}</dt><dd>{num(state.computer.free_disk / 1e9, 0)} {t("gb")}</dd>
        {state.computer.card && <><dt>{t("graphicsCard")}</dt><dd>{state.computer.card}. {t("cardNotUsed")}</dd></>}
      </dl>
      {state.recommended === null && <p className="banner" data-testid="none-recommended">{t(memory === null ? "memoryUnknown" : "noModelFits")}</p>}
      <fieldset><legend>{t("chooseModel")}</legend>
        {state.models.map((model) => (
          <label key={model.id} className="check"><input type="radio" name="model" value={model.id} checked={chosen === model.id} onChange={() => setChosen(model.id)} />
            <span><strong>{model.name}</strong>{model.id === state.recommended && <> <Badge tone="validated">{t("recommended")}</Badge></>}<br />
              <span className="muted">{t(`model_${model.id as "e2b" | "e4b"}`)} {t("modelSize", { size: num(model.size / 1e9, 1), memory: num(model.uses_memory_gb, 0), needs: model.computer_gb })}</span></span></label>))}
      </fieldset>
    </section>
  );
}

function Consent({ model, busy, onDownload, onFolder }:
  { model: SetupModel; busy: boolean; onDownload: () => void; onFolder: (folder: string) => void }) {
  const { t, num } = useI18n();
  const [key, setKey] = useState(false);
  const [folder, setFolder] = useState("");
  return (
    <section className="card" data-testid="step-consent">
      <h2>2. {t("whatIsBrought")}</h2>
      <div className="table-wrap"><table>
        <thead><tr><th>{t("what")}</th><th>{t("fromWhere")}</th><th className="num">{t("size")}</th><th>{t("licence")}</th></tr></thead>
        <tbody>{model.consent.map((item) => (
          <tr key={item.name}><td>{item.name}</td><td>{item.site}</td><td className="num">{num(item.size / 1e9, 2)} {t("gb")}</td>
            <td><a href={item.licence_url} target="_blank" rel="noreferrer">{item.licence}</a></td></tr>))}</tbody>
      </table></div>
      <p>{t("consentText")}</p>
      <div className="actions">
        <button type="button" className="primary" disabled={busy} onClick={onDownload} data-testid="download-now">{t("downloadNow")}</button>
        <button type="button" disabled={busy} onClick={() => setKey(!key)} aria-expanded={key} data-testid="have-key">{t("haveKey")}</button>
      </div>
      {key && <form className="form" onSubmit={(event) => { event.preventDefault(); onFolder(folder); }}>
        <label>{t("folderOnKey")}<input name="folder" required value={folder} dir="ltr" placeholder="E:\polisight-model" onChange={(e) => setFolder(e.target.value)} /></label>
        <p className="muted small">{t("folderHelp")}</p>
        <div className="actions"><button type="submit" className="primary" disabled={busy} data-testid="install-from">{t("installFromFolder")}</button></div></form>}
    </section>
  );
}

function Prepare({ model, busy, onPrepare }: { model: SetupModel; busy: boolean; onPrepare: (folder: string) => void }) {
  const { t } = useI18n();
  const [folder, setFolder] = useState("");
  return (
    <details className="card" data-testid="prepare"><summary>{t("prepareKey")}</summary>
      <p className="muted">{t("prepareHelp", { model: model.name })}</p>
      <form className="form" onSubmit={(event) => { event.preventDefault(); onPrepare(folder); }}>
        <label>{t("folderToWrite")}<input name="prepared" required value={folder} dir="ltr" placeholder="D:\polisight-model" onChange={(e) => setFolder(e.target.value)} /></label>
        <div className="actions"><button type="submit" disabled={busy}>{t("downloadToFolder")}</button></div></form></details>
  );
}

export function Setup({ code }: { code: string }) {
  const { t, tk, num, date } = useI18n();
  const api = setupApi(code);
  const [state, setState] = useState<SetupState | null>(null);
  const [chosen, setChosen] = useState("");
  const [error, setError] = useState("");
  const [closed, setClosed] = useState(false);
  const load = async () => {
    try { setState(await api.state()); } catch (caught) { setError((caught as Error).message); }
  };
  const busy = state?.work.busy ?? false;
  useEffect(() => { void load(); }, []);                                    // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!busy || closed) return undefined;
    const timer = window.setInterval(() => { void load(); }, 1000);
    return () => window.clearInterval(timer);
  }, [busy, closed]);                                                       // eslint-disable-line react-hooks/exhaustive-deps
  const act = async (action: () => Promise<unknown>) => {
    setError("");
    try { await action(); } catch (caught) { setError((caught as Error).message); }
    await load();
  };
  if (closed) return <main className="page"><p className="empty" data-testid="assistant-closed">{t("assistantClosed")}</p></main>;
  if (state === null) return <main className="page">{error && <p className="error" role="alert">{error}</p>}</main>;
  const id = chosen || state.installed?.model_id || state.recommended || state.models[state.models.length - 1].id;
  const model = state.models.find((one) => one.id === id) ?? state.models[0];
  const installed = state.installed;
  const missing = !state.engine.windows && state.engine.program === null;
  return (
    <main className="page" data-testid="setup">
      <div className="page-head"><h1>{t("setupTitle")}</h1></div>
      <p className="note">{t("setupNote")}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {state.work.error && <p className="error" role="alert" data-testid="work-error">{state.work.problem && <>{tk("problem_", state.work.problem)}<br /></>}<span className="small">{state.work.error}</span></p>}
      {state.work.stopped && <p className="banner" data-testid="work-stopped">{t("workStopped")}</p>}
      {busy && <section className="card"><Working state={state} stop={() => void act(api.stop)} /></section>}
      {installed && !busy && (
        <section className="card" data-testid="step-verdict">
          <h2>{installed.name}</h2>
          <p className="muted">{t("installedIn")} <code>{state.folder}</code>, {num(state.used / 1e9, 1)} {t("gb")}. {t("engineIs", { version: installed.engine_version })}</p>
          {Object.keys(installed.verdicts).length === 0 ? <p className="banner">{t("notTested")}</p> : <>
            <h3>{t("verdictTitle")}</h3>
            <Verdicts verdicts={installed.verdicts} />
            <p className="muted small">{t("testedAt", { when: date(installed.tested_at) })} {t("verdictHelp")}</p>
            <details><summary>{t("testDetails")}</summary>
              <table><tbody>{installed.report.map((row) => (
                <tr key={row.name}><td>{inWords(row.name, tk)}</td><td className="num">{row.value}</td><td>{row.verdict}</td></tr>))}</tbody></table></details></>}
          <div className="actions">
            <button type="button" className={Object.keys(installed.verdicts).length === 0 ? "primary" : ""} onClick={() => void act(api.test)} data-testid="run-test">{t("runTest")}</button>
            <button type="button" onClick={() => { if (window.confirm(t("removeModelConfirm"))) void act(api.remove); }} data-testid="remove-model">{t("removeModel")}</button>
          </div>
        </section>)}
      {missing && <p className="banner" data-testid="engine-missing">{t("engineMissing")}</p>}
      <Choice state={state} chosen={model.id} setChosen={setChosen} />
      {!missing && installed?.model_id !== model.id && <Consent model={model} busy={busy} onDownload={() => void act(() => api.download(model.id))} onFolder={(folder) => void act(() => api.from(folder))} />}
      <Prepare model={model} busy={busy} onPrepare={(folder) => void act(() => api.prepare(folder, model.id))} />
      <div className="actions"><button type="button" onClick={() => {
        if (busy && !window.confirm(t("closeBusy"))) return;
        void api.close().finally(() => setClosed(true));
      }} data-testid="close-assistant">{t("closeAssistant")}</button></div>
      <p className="muted small">{t("engineOffline")}</p>
    </main>
  );
}
