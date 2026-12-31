// PoliSight on one computer: the first start, the page on this computer, and the demonstration.
import { useState, type FormEvent } from "react";
import { api, ApiError, waitForJob, type Job } from "./api";
import { useI18n } from "./i18n";
import { Verdicts } from "./Setup";
import { Async, JobProgress, useLoad } from "./ui";

/** Shown once, at the address that the program opens: it holds a code that proves who started it. */
export function Welcome({ code, onDone }: { code: string; onDone: () => void }) {
  const { t } = useI18n();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState("");
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    if (password !== again) { setError(t("passwordsDiffer")); return; }
    try {
      await api.firstStart(code, username, password);
      window.location.hash = "#/";
      onDone();
    } catch (caught) { setError(caught instanceof ApiError && caught.status === 403 ? t("openFromWindow") : (caught as Error).message); }
  };
  return (
    <main className="login wide">
      <form className="card form" onSubmit={submit} data-testid="welcome">
        <h1>{t("welcome")}</h1>
        <p>{t("welcomeText")}</p>
        <ul>
          <li>{t("welcomeAlone")}</li>
          <li>{t("welcomeDisk")}</li>
          <li>{t("welcomeForgotten")}</li>
        </ul>
        <label>{t("yourName")}<input name="username" autoComplete="username" required maxLength={64} pattern="[A-Za-z0-9._\-]+"
          title={t("nameHelp")} value={username} onChange={(e) => setUsername(e.target.value)} /></label>
        <label>{t("choosePassword")}<input name="password" type="password" autoComplete="new-password" required minLength={12}
          value={password} onChange={(e) => setPassword(e.target.value)} /></label>
        <label>{t("passwordAgain")}<input name="again" type="password" autoComplete="new-password" required minLength={12}
          value={again} onChange={(e) => setAgain(e.target.value)} /></label>
        {error && <p className="error" role="alert">{error}</p>}
        <button type="submit" className="primary">{t("begin")}</button>
        <p className="note">{t("onComputer")}</p>
      </form>
    </main>
  );
}

/** A study on invented data, to try PoliSight without a file. */
export function Demonstration({ onDone }: { onDone: () => void }) {
  const { t, pick, lang } = useI18n();
  const [about] = useLoad(api.computer, []);
  const [chosen, setPack] = useState("");
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState("");
  const packs = about.state === "ready" ? about.data.demonstrations : [];
  const pack = chosen || packs[0]?.id || "";
  const start = async () => {
    setError("");
    try {
      const final = await waitForJob((await api.addDemonstration(pack, lang)).job, setJob);
      if (final.status === "failed") setError(final.error);
    } catch (caught) { setError((caught as Error).message); }
    setJob(null);
    onDone();
  };
  return (
    <section className="card" data-testid="demonstration">
      <h2>{t("tryIt")}</h2><p className="muted">{t("tryItHelp")}</p>
      {error && <p className="error" role="alert">{error}</p>}
      {job && <JobProgress job={job} />}
      <div className="actions">
        <select aria-label={t("studyPack")} value={pack} onChange={(e) => setPack(e.target.value)}>
          {packs.map((one) => <option key={one.id} value={one.id}>{pick(one.title)}</option>)}</select>
        <button type="button" className="primary" disabled={job !== null || packs.length === 0} onClick={start} data-testid="add-demonstration">{t("addDemonstration")}</button>
      </div>
    </section>
  );
}

/** The language model of this computer: installed by another program, the assistant. */
function PrivateModel() {
  const { t } = useI18n();
  const [state, reload] = useLoad(api.privateModel, []);
  const [asked, setAsked] = useState(false);
  const [error, setError] = useState("");
  const open = async () => {
    setError("");
    try { await api.openAssistant(); setAsked(true); } catch (caught) { setError((caught as Error).message); }
  };
  return (
    <section className="card" data-testid="private-model">
      <h2>{t("languageModel")}</h2>
      <Async value={state}>{(data) => (
        <>
          {data.own_server ? <p>{t("ownServer")}</p> : data.installed === null ? <p>{t("noPrivateModel")}</p> : <>
            <p><strong>{data.installed.name}</strong>. {data.assistant ? t("assistantOpen") : data.running ? t("modelRuns") : data.problem || t("modelIdle")}</p>
            <Verdicts verdicts={data.installed.verdicts} /></>}
          {error && <p className="error" role="alert">{error}</p>}
          {asked && <p className="banner">{t("assistantOpens")}</p>}
          <div className="actions">
            <button type="button" onClick={open} data-testid="open-assistant">{t(data.installed ? "manageModel" : "installModel")}</button>
            <button type="button" onClick={() => { setAsked(false); reload(); }}>{t("refresh")}</button></div>
        </>)}</Async>
    </section>
  );
}

export function Computer({ version }: { version: string }) {
  const { t } = useI18n();
  const [about] = useLoad(api.computer, []);
  const [stopped, setStopped] = useState(false);
  const [error, setError] = useState("");
  const stop = async () => {
    if (!window.confirm(t("stopConfirm"))) return;
    try { await api.stopPoliSight(); setStopped(true); } catch (caught) { setError((caught as Error).message); }
  };
  if (stopped) return <p className="empty" data-testid="stopped">{t("stopped")}</p>;
  return (
    <Async value={about}>{(data) => (
      <><section className="card" data-testid="computer">
        <h2>{t("thisComputer")}</h2>
        <dl>
          <dt>{t("codeVersion")}</dt><dd>{version}</dd>
          <dt>{t("folderOfStudies")}</dt><dd><code>{data.home}</code></dd>
          <dt>{t("address")}</dt><dd><code>{data.address}</code></dd>
        </dl>
        <p>{t("welcomeDisk")}</p>
        <p>{t("colleague")}</p>
        {error && <p className="error" role="alert">{error}</p>}
        <div className="actions"><button type="button" onClick={stop} data-testid="stop-polisight">{t("stopPoliSight")}</button></div>
      </section><PrivateModel /></>)}</Async>
  );
}
