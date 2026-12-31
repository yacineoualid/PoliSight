// Follow-up of recommendations: owner, due date, status, and who changed what. Nothing is sent to anybody.
import { useState, type FormEvent } from "react";
import { api, type Finding, type Followed } from "./api";
import { useI18n } from "./i18n";
import { Async, Badge, useLoad } from "./ui";

const TONE: Record<string, string> = {
  proposed: "candidate", accepted: "validated", in_progress: "candidate", done: "validated", dropped: "rejected" };

function ChangeForm({ item, statuses, onDone }: { item: Followed; statuses: string[]; onDone: () => void }) {
  const { t, tk } = useI18n();
  const [status, setStatus] = useState(item.status);
  const [owner, setOwner] = useState(item.owner);
  const [due, setDue] = useState(item.due);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const save = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    try { await api.changeRecommendation(item.id, { status, owner, due, note }); setNote(""); onDone(); }
    catch (caught) { setError((caught as Error).message); }
  };
  return (
    <form className="form follow" onSubmit={save} data-testid="change">
      <label>{t("status")}
        <select value={status} onChange={(e) => setStatus(e.target.value)} name="status">
          {statuses.map((name) => <option key={name} value={name}>{tk("follow_", name)}</option>)}
        </select></label>
      <label>{t("owner")}<input name="owner" value={owner} maxLength={200} placeholder={t("ownerHint")} onChange={(e) => setOwner(e.target.value)} /></label>
      <label>{t("due")}<input name="due" type="date" value={due} onChange={(e) => setDue(e.target.value)} /></label>
      <label>{t("changeNote")}<input name="note" value={note} maxLength={2000} onChange={(e) => setNote(e.target.value)} /></label>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="actions"><button type="submit" className="primary">{t("save")}</button></div>
    </form>
  );
}

function FollowedCard({ item, statuses, reload }: { item: Followed; statuses: string[]; reload: () => void }) {
  const { t, tk, date, day } = useI18n();
  return (
    <article className="card" data-testid="recommendation" data-status={item.status} data-id={item.id}>
      <header className="card-head">
        <h2 lang={item.language}>{item.title}</h2>
        <span className="badges">
          {item.overdue && <Badge tone="rejected">{t("overdue")}</Badge>}
          <Badge tone={TONE[item.status] ?? "candidate"}>{tk("follow_", item.status)}</Badge></span>
      </header>
      <p lang={item.language}>{item.text}</p>
      {item.lost.length > 0 && <p className="banner" data-testid="lost">{t("basisLost", { list: item.lost.join(", ") })}</p>}
      <p className="muted small">
        {t("cites")}{t("colon")}<a href={`#/runs/${item.run}/findings`}>{item.rests_on.join(", ")}</a>
        {item.owner && <> · {t("owner")}{t("colon")}{item.owner}</>}{item.due && <> · {t("due")}{t("colon")}{day(item.due)}</>}</p>
      <details>
        <summary>{t("history")} ({item.history.length})</summary>
        <ul className="plain" data-testid="history">{item.history.map((event, index) => (
          <li key={index}>{date(event.at)}, {event.by} ({tk("role_", event.role)}): {tk("follow_", event.status)}
            {event.owner && `, ${event.owner}`}{event.due && `, ${t("due").toLowerCase()} ${day(event.due)}`}
            {event.note && <>. {event.note}</>}</li>))}</ul>
      </details>
      <details>
        <summary>{t("recordChange")}</summary>
        <ChangeForm key={item.history.length} item={item} statuses={statuses} onDone={reload} />
      </details>
    </article>
  );
}

export function Recommendations() {
  const { t, tk } = useI18n();
  const [value, reload] = useLoad(api.recommendations, []);
  const [filter, setFilter] = useState("all");
  return (
    <>
      <div className="page-head"><h1>{t("recommendations")}</h1>
        <a className="button" href="/api/recommendations.csv" download data-testid="export-recommendations">{t("exportList")}</a></div>
      <p className="note">{t("followNote")}</p>
      <Async value={value}>{(data) => {
        if (data.recommendations.length === 0) return <p className="empty" data-testid="no-recommendations">{t("noRecommendations")}</p>;
        const shown = data.recommendations.filter((item) => filter === "all" || item.status === filter);
        return (
          <>
            <div className="chips" role="group" aria-label={t("status")}>
              {["all", ...data.statuses.filter((name) => data.recommendations.some((item) => item.status === name))].map((name) => (
                <button key={name} type="button" aria-pressed={filter === name} onClick={() => setFilter(name)}>
                  {name === "all" ? t("all") : tk("follow_", name)}</button>))}
            </div>
            {shown.map((item) => <FollowedCard key={item.id} item={item} statuses={data.statuses} reload={reload} />)}
          </>
        );
      }}</Async>
    </>
  );
}

/** A reviewer writes a recommendation of their own. It rests on results they accepted. */
export function WriteRecommendation({ run, findings }: { run: number; findings: Finding[] }) {
  const { t, lang, pick } = useI18n();
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [basis, setBasis] = useState<string[]>([]);
  const [error, setError] = useState("");
  const accepted = findings.filter((finding) => finding.status === "validated");
  const save = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    try {
      await api.follow(run, { title, text, rests_on: basis, language: lang });
      window.location.hash = "#/recommendations";
    } catch (caught) { setError((caught as Error).message); }
  };
  if (!open) return <p><button type="button" onClick={() => setOpen(true)} disabled={accepted.length === 0}
                               data-testid="write-recommendation">{t("writeRecommendation")}</button>
    {accepted.length === 0 && <span className="muted"> {t("writeNeedsAccepted")}</span>}</p>;
  return (
    <form className="card form" onSubmit={save} data-testid="new-recommendation">
      <h2>{t("writeRecommendation")}</h2>
      <label>{t("recTitle")}<input name="title" required maxLength={300} value={title} onChange={(e) => setTitle(e.target.value)} /></label>
      <label>{t("recText")}<textarea name="text" required maxLength={4000} rows={3} value={text} onChange={(e) => setText(e.target.value)} /></label>
      <fieldset><legend>{t("restsOn")}</legend>
        <div className="checks">{accepted.map((finding) => (
          <label key={finding.id}><input type="checkbox" checked={basis.includes(finding.id)}
            onChange={() => setBasis((now) => now.includes(finding.id) ? now.filter((id) => id !== finding.id) : [...now, finding.id])} />
            {finding.id}. {pick(finding.statement.text).slice(0, 140)}</label>))}</div>
      </fieldset>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="actions"><button type="submit" className="primary">{t("save")}</button>
        <button type="button" onClick={() => setOpen(false)}>{t("cancel")}</button></div>
    </form>
  );
}
