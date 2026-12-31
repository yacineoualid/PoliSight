// The text of an evaluation question: PoliSight's own sentences, or those of a local model that a reviewer accepted.
import { useRef, useState, type FormEvent } from "react";
import { api, can, type Me, type Reading, type ReadingClaim, type ReadingDraft, type ReadingPoint, type ReadingSection } from "./api";
import { useI18n } from "./i18n";
import { ReadClosely } from "./Setup";
import { Badge } from "./ui";

const STEP: Record<string, string> = { solid: "validated", reserved: "candidate", fragile: "rejected", none: "rejected" };

function Claims({ claims }: { claims: ReadingClaim[] }) {
  return <>{claims.map((claim, index) => (
    <p key={index}>{claim.text}{claim.mention && <> <span className="mention">{claim.mention}</span></>}</p>))}</>;
}

function EditClaims({ claims, onSave, onCancel }:
  { claims: ReadingClaim[]; onSave: (claims: ReadingClaim[]) => Promise<void>; onCancel: () => void }) {
  const { t } = useI18n();
  const [texts, setTexts] = useState(claims.map((claim) => claim.text));
  const save = (event: FormEvent) => {
    event.preventDefault();
    void onSave(claims.map((claim, index) => ({ ...claim, text: texts[index].trim() })).filter((claim) => claim.text));
  };
  return (
    <form className="form" onSubmit={save} data-testid="edit-text">
      {claims.map((claim, index) => (
        <label key={index}>{t("sentence")} {index + 1} ({claim.cites.join(", ")})
          <textarea rows={3} maxLength={600} value={texts[index]}
                    onChange={(e) => setTexts((now) => now.map((text, at) => at === index ? e.target.value : text))} /></label>))}
      <p className="muted small">{t("editHelp")}</p>
      <div className="actions"><button type="submit" className="primary" disabled={!texts.some((text) => text.trim())}>{t("save")}</button>
        <button type="button" onClick={onCancel}>{t("cancel")}</button></div>
    </form>
  );
}

/** A text of the model as the evaluators see it, with the decision of the reviewer. */
function DraftBox({ run, question, section, draft, me, canReview, onChange }:
  { run: number; question: string; section: string; draft: ReadingDraft; me: Me; canReview: boolean; onChange: () => void }) {
  const { t, lang } = useI18n();
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState("");
  const accepted = draft.state !== "draft";
  const decide = async (state: string, claims?: ReadingClaim[]) => {
    setError("");
    try {
      await api.reviewReading(run, question, section, { state, language: lang, claims });
      setEditing(false);
      onChange();
    } catch (caught) { setError((caught as Error).message); }
  };
  const usable = draft.stands && !draft.waiting;
  return (
    <div className={accepted && draft.stands ? "actions-only" : "proposal"} data-testid="reading-draft" data-state={draft.state}>
      {!(accepted && draft.stands) && <>
        <p className="eyebrow">{t("draftedBy", { model: draft.model })}</p>
        <ReadClosely verdicts={me.model_verdicts} use="texts" />
        {!editing && <Claims claims={draft.claims} />}
        {!draft.stands && <p className="note small">{t("textOutdated")}</p>}
        {draft.waiting && <p className="note small">{t("textWaiting")}</p>}</>}
      {editing && <EditClaims claims={draft.claims} onSave={(claims) => decide("edited", claims)} onCancel={() => setEditing(false)} />}
      {error && <p className="error" role="alert">{error}</p>}
      {canReview && !editing && (
        <div className="actions">
          {!accepted && usable && <button type="button" className="primary" data-testid="accept-text" onClick={() => decide("accepted")}>{t("accept")}</button>}
          {usable && <button type="button" data-testid="edit-text-button" onClick={() => setEditing(true)}>{t("edit")}</button>}
          <button type="button" data-testid="reject-text" onClick={() => decide("rejected")}>{t(accepted ? "withdrawText" : "reject")}</button>
        </div>)}
    </div>
  );
}

function OpenRecommendation({ run, claim, basis }: { run: number; claim: ReadingClaim; basis: string[] }) {
  const { t, lang } = useI18n();
  const [open, setOpen] = useState(false);
  const [title, setTitle] = useState("");
  const [text, setText] = useState(claim.text);
  const [error, setError] = useState("");
  const rests = claim.cites.length > 0 ? claim.cites : basis;
  const save = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    try {
      await api.follow(run, { title, text, rests_on: rests, language: lang });
      window.location.hash = "#/recommendations";
    } catch (caught) { setError((caught as Error).message); }
  };
  if (!open) return <button type="button" className="quiet" data-testid="point-to-recommendation" onClick={() => setOpen(true)}>{t("openRecommendation")}</button>;
  return (
    <form className="form proposal" onSubmit={save} data-testid="point-recommendation">
      <label>{t("recTitle")}<input name="title" required maxLength={300} value={title} onChange={(e) => setTitle(e.target.value)} /></label>
      <label>{t("recText")}<textarea name="text" required maxLength={4000} rows={3} value={text} onChange={(e) => setText(e.target.value)} /></label>
      <p className="muted small">{t("restsOn")}{t("colon")}{rests.join(", ")}</p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="actions"><button type="submit" className="primary">{t("save")}</button>
        <button type="button" onClick={() => setOpen(false)}>{t("cancel")}</button></div>
    </form>
  );
}

function SectionView({ section, run, question, me, basis, onChange }:
  { section: ReadingSection; run: number; question: string; me: Me; basis: string[]; onChange: () => void }) {
  const { t } = useI18n();
  const reviewer = can(me, "reviewer");
  return (
    <section className={`reading-${section.id}`} data-testid="reading-section" data-section={section.id} data-by={section.by}>
      <h3>{section.title}{section.label && <> <Badge tone={STEP[section.step ?? "none"]}>{section.label}</Badge></>}</h3>
      {section.id === "next" ? (section.claims ?? []).map((claim, index) => (
        <div key={index} className="next-point"><Claims claims={[claim]} />
          {reviewer && !me.received && (claim.cites.length > 0 || basis.length > 0) && <OpenRecommendation run={run} claim={claim} basis={basis} />}</div>))
        : section.claims && <Claims claims={section.claims} />}
      {(section.reasons ?? section.items) && <ul>{(section.reasons ?? section.items ?? []).map((text) => <li key={text}>{text}</li>)}</ul>}
      {section.by === "model" && <p className="muted small" data-testid="written-by">{t("acceptedText", { model: section.model ?? "", name: section.reviewer ?? "" })}</p>}
      {section.draft && me.role !== "decision_maker" && (section.draft.state === "draft" || reviewer || !section.draft.stands) &&
        <DraftBox run={run} question={question} section={section.id} draft={section.draft} me={me} canReview={reviewer} onChange={onChange} />}
    </section>
  );
}

function PointRow({ run, question, point }: { run: number; question: string; point: ReadingPoint }) {
  const { t } = useI18n();
  const [now, setNow] = useState(point);
  const [stored, setStored] = useState(point);
  const [error, setError] = useState("");
  const last = useRef<Promise<void>>(Promise.resolve());
  // One change after the other: each request holds the whole note, and an earlier one must not arrive last.
  const save = (next: ReadingPoint) => {
    setNow(next);
    setError("");
    last.current = last.current.then(async () => {
      try {
        await api.notePoint(run, question, next.id, { done: next.done, comment: next.comment, in_report: next.in_report });
        setStored(next);
      } catch (caught) { setError((caught as Error).message); }
    });
  };
  const saved = now.done === stored.done && now.comment === stored.comment && now.in_report === stored.in_report;
  return (
    <li data-testid="point" data-point={point.id} data-saved={saved}>
      <label className="check"><input type="checkbox" checked={now.done} onChange={(e) => save({ ...now, done: e.target.checked })} />
        <span><strong>{now.title}.</strong> {now.text}</span></label>
      <div className="point-note">
        <input aria-label={`${t("comment")}${t("colon")}${now.title}`} placeholder={t("comment")} maxLength={1000} value={now.comment}
               onChange={(e) => setNow({ ...now, comment: e.target.value })} onBlur={() => { if (now.comment !== stored.comment) save(now); }} />
        <label className="check"><input type="checkbox" checked={now.in_report} onChange={(e) => save({ ...now, in_report: e.target.checked })} />
          {t("inReport")}</label></div>
      {error && <p className="error" role="alert">{error}</p>}
    </li>
  );
}

export function ReadingText({ reading, run, me, onChange }: { reading: Reading; run: number; me: Me; onChange: () => void }) {
  const { t } = useI18n();
  const brief = reading.sections.find((section) => section.id === "brief");
  const basis = [...new Set((brief?.claims ?? []).flatMap((claim) => claim.cites))];
  const all = reading.sections.filter((section) => section.claims !== undefined);
  // The notes of the evaluators stay with them: a received study shows the texts alone.
  const inside = me.role !== "decision_maker", points = me.received ? [] : reading.points;
  return (
    <div className="reading" lang={reading.language} data-testid="reading" data-template={reading.template}>
      {reading.sections.map((section) => (
        <SectionView key={`${section.id}-${section.draft?.state ?? ""}`} section={section} run={run} question={reading.question} me={me} basis={basis} onChange={onChange} />))}
      {reading.others > 0 && <p className="muted small">{t("otherResults", { n: reading.others })}</p>}
      {all.length > 0 && all.some((section) => section.by === "rules" && (section.claims ?? []).length > 0) &&
        <p className="muted small" data-testid="by-polisight">{t(all.every((section) => section.by === "rules") ? "byPoliSight" : "restByPoliSight")}</p>}
      {inside && points.length > 0 && (
        <details className="points" data-testid="points"><summary>{t("pointsToConsider", { n: points.length })}</summary>
          <p className="muted small">{t("pointsNote")}</p>
          <ul className="plain">{points.map((point) => <PointRow key={point.id} run={run} question={reading.question} point={point} />)}</ul></details>)}
      {!inside && reading.points.length > 0 && <section><h3>{t("notedPoints")}</h3>
        <ul>{reading.points.map((point) => <li key={point.id}>{point.text} {point.comment}</li>)}</ul></section>}
    </div>
  );
}
