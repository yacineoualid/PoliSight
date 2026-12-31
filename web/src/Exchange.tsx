// A review from another computer. PoliSight writes a file and reads an answer; a person sends them. Personal mode only.
import { useState, type FormEvent } from "react";
import { api, can, type AnswerRecorded, type AnswerShown, type Exchange, type Me } from "./api";
import { useI18n } from "./i18n";
import { Async, Badge, useLoad } from "./ui";

const DECISION: Record<string, string> = { accepted: "validated", amended: "validated", rejected: "rejected" };

/** On the page of studies: the file that a colleague sent. */
export function OpenReview() {
  const { t } = useI18n();
  const [error, setError] = useState("");
  const open = async (file: File | undefined) => {
    if (!file) return;
    setError("");
    try { window.location.hash = `#/runs/${(await api.openReview(file)).run}/exchange`; } catch (caught) { setError((caught as Error).message); }
  };
  return (
    <details className="card" data-testid="open-review"><summary>{t("openReview")}</summary>
      <p className="muted">{t("openReviewHelp")}</p>
      <label>{t("reviewFile")}<input type="file" accept=".zip" data-testid="review-file" onChange={(e) => { void open(e.target.files?.[0]); e.target.value = ""; }} /></label>
      {error && <p className="error" role="alert">{t("fileRefused")}{t("colon")}{error}</p>}
    </details>
  );
}

const Code = ({ value }: { value: string }) => <strong className="code" dir="ltr" data-testid="code">{value}</strong>;

function Ask({ run, state, reload }: { run: number; state: Exchange; reload: () => void }) {
  const { t, date } = useI18n();
  const [quotes, setQuotes] = useState(true);
  const [error, setError] = useState("");
  const held = state.holds, sent = state.sent ?? [];
  if (!held || held.findings === 0) return <section className="card"><h2>{t("askColleague")}</h2><p className="empty">{t("nothingToReview")}</p></section>;
  const write = async () => { setError(""); try { await api.askReview(run, quotes); reload(); } catch (caught) { setError((caught as Error).message); } };
  const left = quotes ? 0 : held.quotes.length;
  return (
    <section className="card" data-testid="ask-review">
      <h2>{t("askColleague")}</h2><p className="muted">{t("askColleagueHelp")}</p>
      <div className="horizons">
        <div><h3>{t("fileHolds")}</h3><ul data-testid="file-holds">
          <li>{t("holdsResults", { n: held.findings - left, tables: held.tables })}</li>
          {held.plan && <li>{t("holdsPlan")}</li>}
          <li>{t("holdsDeclared")}</li>
          {held.texts + held.evidence > 0 && <li>{t("holdsTexts", { texts: held.texts, evidence: held.evidence })}</li>}
          {held.decisions > 0 && <li>{t("holdsDecisions", { n: held.decisions })}</li>}</ul></div>
        <div><h3>{t("fileLacks")}</h3><ul><li>{t("lacksData")}</li><li>{t("lacksNames")}</li><li>{t("lacksNotes")}</li></ul></div></div>
      {held.quotes.length > 0 && <label className="check"><input type="checkbox" checked={quotes} data-testid="with-quotes" onChange={(e) => setQuotes(e.target.checked)} />{t("withQuotes", { n: held.quotes.length, ids: held.quotes.join(", ") })}</label>}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="actions"><button type="button" className="primary" data-testid="write-file" onClick={() => void write()}>{t("writeFile")}</button></div>
      {sent.length > 0 && <div className="table-wrap"><table><tbody>{[...sent].reverse().map((file) => (
        <tr key={file.round} data-testid="sent-file"><td>{t("fileNumber", { n: file.round })}</td><td>{file.by} · {date(file.at)}</td><td className="num">{Math.max(1, Math.round(file.size / 1000))} kB</td>
          <td><a href={api.requestFile(run, file.round)} download data-testid="request-link">{t("save")}</a></td></tr>))}</tbody></table>
        <p className="note">{t("youSend")}</p></div>}
    </section>
  );
}

function Shown({ answer }: { answer: AnswerShown }) {
  const { t, tk, pick, date } = useI18n();
  return (
    <>
      <p>{t("answerOf", { name: answer.name, n: answer.round, date: date(answer.at) })}</p>
      {answer.own ? <p className="banner" data-testid="own-answer">{t("ownAnswer")}</p>
        : <p className="note" data-testid="compare-code">{t("compareCode", { name: answer.name })} <Code value={answer.code} /> {answer.known.length > 0 && t("codeKnown", { name: answer.known[0]?.name ?? "", date: date(answer.known[0]?.at ?? "") })}</p>}
      <div className="table-wrap"><table><thead><tr><th>{t("findings")}</th><th /><th>{t("decision")}</th><th>{t("comment")}</th></tr></thead>
        <tbody>{answer.decisions.map((item) => (
          <tr key={item.finding} data-testid="answer-decision"><td>{item.finding}</td><td>{pick(item.statement)}</td>
            <td><Badge tone={DECISION[item.decision] ?? "neutral"}>{tk("dec_", item.decision)}</Badge>{item.name && ` ${item.name}`}</td><td>{item.comment}</td></tr>))}</tbody></table></div>
      {answer.evidence.length + answer.texts.length > 0 && <p>{t("alsoDecided", { evidence: answer.evidence.length, texts: answer.texts.length })}</p>}
      {answer.skipped.length > 0 && <p className="note">{t("changedSince", { ids: answer.skipped.join(", ") })}</p>}
      <p>{t(answer.signoff ? "answerSigned" : "answerNotSigned")}</p>
    </>
  );
}

function Receive({ run, state, onChange }: { run: number; state: Exchange; onChange: () => void }) {
  const { t, date } = useI18n();
  const [file, setFile] = useState<File | null>(null);
  const [shown, setShown] = useState<AnswerShown | null>(null);
  const [done, setDone] = useState<AnswerRecorded | null>(null);
  const [error, setError] = useState("");
  const recorded = state.answers ?? [];
  if ((state.sent ?? []).length === 0) return null;
  const read = async (chosen: File | undefined) => {
    if (!chosen) return;
    setError(""); setShown(null); setDone(null); setFile(chosen);
    try { setShown(await api.readAnswer(run, chosen)); } catch (caught) { setError((caught as Error).message); }
  };
  const record = async () => {
    if (!file) return;
    try { setDone(await api.recordAnswer(run, file)); setShown(null); onChange(); } catch (caught) { setError((caught as Error).message); }
  };
  return (
    <section className="card" data-testid="receive-answer">
      <h2>{t("theirAnswer")}</h2>
      <label>{t("answerFile")}<input type="file" accept=".json" data-testid="answer-file" onChange={(e) => { void read(e.target.files?.[0]); e.target.value = ""; }} /></label>
      {error && <p className="error" role="alert" data-testid="answer-error">{t("fileRefused")}{t("colon")}{error}</p>}
      {shown && <div data-testid="answer-shown"><Shown answer={shown} />
        <div className="actions"><button type="button" className="primary" data-testid="record-answer" onClick={() => void record()}>{t("recordDecisions")}</button>
          <button type="button" onClick={() => setShown(null)}>{t("cancel")}</button></div></div>}
      {done && <p className="note" role="status" data-testid="answer-recorded">{t("decisionsRecorded", { n: done.decisions, name: done.name })} {t(done.signed_off ? "reviewIsOver" : "reviewNotComplete", { n: done.waiting })}</p>}
      {recorded.length > 0 && <div className="table-wrap"><table><tbody>{recorded.map((item) => (
        <tr key={item.recorded_at + item.code} data-testid="recorded"><td>{t("fileNumber", { n: item.round })}</td><td>{item.name}</td><td><Code value={item.code} /></td>
          <td>{t("nResults", { n: item.decisions })}</td><td>{date(item.recorded_at)}</td></tr>))}</tbody></table></div>}
    </section>
  );
}

function Reply({ run, me, state, reload }: { run: number; me: Me; state: Exchange; reload: () => void }) {
  const { t, date } = useI18n();
  const [name, setName] = useState(me.username);
  const [error, setError] = useState("");
  const origin = state.received, made = state.decided ?? { decisions: 0, evidence: 0, texts: 0 }, some = made.decisions + made.evidence + made.texts > 0;
  if (!origin) return null;
  const write = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    try {
      await api.writeAnswer(run, name);
      const link = document.createElement("a");
      link.href = api.answerFile(run); link.download = ""; document.body.append(link); link.click(); link.remove();
      reload();
    } catch (caught) { setError((caught as Error).message); }
  };
  return (
    <section className="card" data-testid="reply">
      <h2>{t("yourAnswer")}</h2><p>{t("receivedFrom", { who: origin.by, n: origin.round })} · {date(origin.at)}</p><p className="muted">{t("receivedHelp")}</p>
      <ol><li><a href={`#/runs/${run}/findings`}>{t("decideResults")}</a>: {t("decidedSoFar", { n: made.decisions, total: state.total ?? 0 })}</li>
        <li>{t("signItOff")} {state.signed_off ? <Badge tone="validated">{t("signedOff")}</Badge> : <Badge tone="candidate">{t("notSignedOff")}</Badge>}</li>
        <li>{t("saveAnswer")}</li></ol>
      {!origin.quotes && <p className="note">{t("quotesLeftOut")}</p>}
      <form className="form" onSubmit={(e) => void write(e)}>
        <label>{t("nameInReport")}<input name="reviewer" required maxLength={64} value={name} onChange={(e) => setName(e.target.value)} /><small>{t("yourNameHelp")}</small></label>
        {error && <p className="error" role="alert">{error}</p>}
        <div className="actions"><button type="submit" className="primary" disabled={!some} data-testid="write-answer">{t("saveMyAnswer")}</button></div></form>
      <p className="note" data-testid="my-code">{t("myCode")} <Code value={state.code ?? ""} /></p>
      {state.answer && <p>{t("youSendAnswer")} <a href={api.answerFile(run)} download data-testid="answer-link">{t("saveAgain")}</a></p>}
    </section>
  );
}

export function ExchangeTab({ run, me, onChange }: { run: number; me: Me; onChange: () => void }) {
  const { t } = useI18n();
  const [value, reload] = useLoad(() => api.exchange(run), [run]);
  return (
    <Async value={value}>{(state) => state.received ? <Reply run={run} me={me} state={state} reload={reload} />
      : can(me, "analyst") ? <><Ask run={run} state={state} reload={reload} /><Receive run={run} state={state} onChange={() => { reload(); onChange(); }} />
        <p className="muted small">{t("whatItProves")}</p></> : null}</Async>
  );
}
