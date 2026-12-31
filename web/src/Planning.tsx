// An evaluation planned before there are any data: what is expected, which designs that allows, how small an effect
// could be seen, and the protocol. Every figure here is a projection.
import { useEffect, useState } from "react";
import { api, type DraftContent, type ExpectedFile, type ExpectedRecord, type FigureName, type Localised, type PlannedFigure, type PlannedSize, type Planning, type PlanningState, type PlanningVersion, type SinceProtocol, type SizeFound } from "./api";
import { AssignmentDetail, assignedBy, Field, Lines, nextId, said, write, type Common, type Framework } from "./Builder";
import { useI18n } from "./i18n";
import { Async, Badge, useLoad } from "./ui";

type Props = Common & { study: number | null; save: (next: DraftContent) => Promise<void> };
const PANELS = ["unit_panel", "place_panel"], PERIODIC = [...PANELS, "time_series"], SOLO = ["contributions", "documents"];
const SHAPES = ["register", "unit_panel", "place_panel", "time_series", "survey", "contributions", "documents"];
const MOMENT: Record<string, string> = { covariate: "before", equity_dimension: "before", stratum: "before", running_variable: "before", treatment: "policy", treatment_received: "policy", outcome: "after" };
const TONE: Record<string, string> = { F: "validated", C: "candidate", N: "rejected" };

export const newVersion = (id: string): PlanningVersion => ({ id, name: { en: "" }, assignment: { mechanism: "undeclared" }, files: [], sizes: [], chosen: {} });
const planningOf = (content: DraftContent): Planning => content.planning ?? { versions: [newVersion("V1")], retained: "", calendar: [], protection: {}, ethics: {} };
/** What a version is called: its name, or its number. */
const called = (version: { id: string; name: Localised }, lang: "en" | "fr") => said(version.name, lang) || version.id;
const whole = (text: string): number | null => (text.trim() === "" ? null : Number(text.replace(/\D/g, "")));

function useVersion(props: Props) {
  const planning = planningOf(props.content);
  const [chosen, choose] = useState(planning.retained || planning.versions[0]?.id || "V1");
  const version = planning.versions.find((v) => v.id === chosen) ?? planning.versions[0] ?? newVersion("V1");
  const put = (patch: Partial<Planning>) => props.set({ ...props.content, planning: { ...planning, ...patch } });
  // The policy is assigned as the version retained says, also when that version changes later.
  const change = (patch: Partial<PlanningVersion>) => props.set({ ...props.content, planning: { ...planning, versions: planning.versions.map((v) => (v.id === version.id ? { ...v, ...patch } : v)) },
    ...(patch.assignment && planning.retained === version.id ? { policy: { ...props.content.policy, assignment: patch.assignment } } : {}) });
  return { planning, version, choose, put, change };
}

function VersionTabs({ planning, version, choose }: { planning: Planning; version: PlanningVersion; choose: (id: string) => void }) {
  const { t, lang } = useI18n();
  return (
    <div className="tabs" role="group" aria-label={t("versions")}>{planning.versions.map((v) => (
      <button key={v.id} type="button" className="tab" aria-pressed={v.id === version.id} aria-current={v.id === version.id || undefined} data-testid={`version-${v.id}`} onClick={() => choose(v.id)}>
        {called(v, lang)}{planning.retained === v.id && ` · ${t("retained")}`}</button>))}</div>
  );
}

// ---- what is expected ----------------------------------------------------------------

function Count({ label, value, name, onChange, help }: { label: string; value: number | null | undefined; name: string; onChange: (n: number | null) => void; help?: string }) {
  return <Field label={label} help={help}><input name={name} inputMode="numeric" size={7} value={value ?? ""} onChange={(e) => onChange(whole(e.target.value))} /></Field>;
}

function FileExpected({ file, version, roles, change, remove }: { file: ExpectedFile; version: PlanningVersion; roles: string[]; change: (patch: Partial<ExpectedFile>) => void; remove: () => void }) {
  const { t, tk, lang } = useI18n();
  const places = file.shape === "place_panel", panel = PANELS.includes(file.shape), solo = SOLO.includes(file.shape), series = file.shape === "time_series";
  const threshold = version.assignment.mechanism === "threshold" && ["register", "survey"].includes(file.shape);
  return (
    <article className="card nested" data-testid="expected-file" data-name={file.id}>
      <header className="card-head"><strong>{file.description || file.id}</strong><button type="button" onClick={remove}>{t("remove")}</button></header>
      <div className="row">
        <Field label={t("description")}><input name="file-description" value={file.description ?? ""} maxLength={300} onChange={(e) => change({ description: e.target.value })} /></Field>
        <Field label={t("studyName")}><input name="file-id" value={file.id} pattern="[a-z][a-z0-9_]*" maxLength={50} onChange={(e) => change({ id: e.target.value })} /></Field>
        <Field label={t("whatIsARow")}><select name="file-shape" value={file.shape} onChange={(e) => change({ shape: e.target.value })}>
          {SHAPES.map((name) => <option key={name} value={name}>{tk("shape_", name)}</option>)}</select></Field>
        <Field label={t("holder")}><input name="holder" value={file.holder ?? ""} maxLength={200} onChange={(e) => change({ holder: e.target.value })} /></Field>
        <Field label={t("availableOn")}><input name="available" value={file.available ?? ""} maxLength={100} onChange={(e) => change({ available: e.target.value })} /></Field></div>
      <div className="row starts">
        {!series && <Count name="inside" label={t(solo ? "howMany" : places ? "placesInside" : "unitsInside")} value={file.inside} onChange={(inside) => change({ inside })} />}
        {!series && !solo && <Count name="outside" label={t(places ? "placesOutside" : "unitsOutside")} value={file.outside} onChange={(outside) => change({ outside })} help={t("outsideHelp")} />}
        {!series && !solo && !places && <><Count name="groups_inside" label={t("groupsInside")} value={file.groups_inside} onChange={(groups_inside) => change({ groups_inside })} help={t("groupsHelp")} />
          <Count name="groups_outside" label={t("groupsOutside")} value={file.groups_outside} onChange={(groups_outside) => change({ groups_outside })} /></>}
        {PERIODIC.includes(file.shape) && <><Field label={t("frequency")}><select name="file-frequency" value={file.frequency ?? ""} onChange={(e) => change({ frequency: e.target.value || null })}>
          <option value="">{t("choose")}</option>{["year", "quarter", "month", "week", "day"].map((name) => <option key={name} value={name}>{tk("period_", name)}</option>)}</select></Field>
          <Count name="before" label={t("periodsBefore")} value={file.before} onChange={(before) => change({ before })} />
          <Count name="after" label={t("periodsAfter")} value={file.after} onChange={(after) => change({ after })} /></>}
        {panel && <Count name="waves" label={t("datesOfEntry")} value={file.waves ?? 1} onChange={(waves) => change({ waves: waves || 1 })} help={t("datesHelp")} />}
        {threshold && <Count name="near" label={t("nearThreshold")} value={file.near} onChange={(near) => change({ near })} help={t("nearHelp")} />}</div>
      {panel && <label className="inline"><input type="checkbox" checked={file.leave ?? false} onChange={(e) => change({ leave: e.target.checked })} />{t("mayLeave")}</label>}
      {threshold && <label className="inline"><input type="checkbox" name="graded" checked={file.graded ?? false} onChange={(e) => change({ graded: e.target.checked })} />{t("graded")}</label>}
      {!solo && <Lines<ExpectedRecord> title={t("willRecord")} testid="records" items={file.records} add={t("addRecord")} onChange={(records) => change({ records })}
        make={() => ({ name: "", label: { en: "" }, role: "outcome", when: panel || series ? "both" : "after" })}>
        {(item, put) => <><input aria-label={t("studyName")} placeholder={t("studyName")} pattern="[a-z][a-z0-9_]*" maxLength={50} value={item.name} onChange={(e) => put({ name: e.target.value })} />
          <input aria-label={t("inWords")} placeholder={t("inWords")} value={said(item.label, lang)} onChange={(e) => put({ label: write(item.label, lang, e.target.value) })} />
          <select aria-label={t("role")} value={item.role} onChange={(e) => put({ role: e.target.value, when: (panel || series) && e.target.value === "outcome" ? "both" : MOMENT[e.target.value] ?? item.when })}>
            {roles.map((name) => <option key={name} value={name}>{tk("role_of_", name)}</option>)}</select>
          <select aria-label={t("moment")} value={item.when} onChange={(e) => put({ when: e.target.value })}>{["before", "policy", "after", "both"].map((name) => <option key={name} value={name}>{tk("when_", name)}</option>)}</select></>}</Lines>}
    </article>
  );
}

export function ExpectedStep(props: Props) {
  const { t, tk, lang } = useI18n();
  const { planning, version, choose, put, change } = useVersion(props);
  const [words] = useLoad(api.planningWords, []);
  const mechanism = version.assignment.mechanism ?? "undeclared";
  const add = () => {
    const id = [1, 2, 3, 4].map((n) => `V${n}`).find((name) => !planning.versions.some((v) => v.id === name)) ?? "V4";
    put({ versions: [...planning.versions, { ...structuredClone(version), id, name: { en: "" } }] });
    choose(id);
  };
  return (
    <section className="card form wide" data-testid="step-expected"><h2>{t("step_expected")}</h2><p className="muted">{t("expectedHelp")}</p>
      <Async value={words}>{(known) => <>
        <VersionTabs planning={planning} version={version} choose={choose} />
        <div className="actions">{planning.versions.length < known.versions && <button type="button" data-testid="add-version" onClick={add}>{t("addVersion")}</button>}
          {planning.versions.length > 1 && <button type="button" onClick={() => { const left = planning.versions.filter((v) => v.id !== version.id); put({ versions: left, retained: planning.retained === version.id ? "" : planning.retained }); choose(left[0]?.id ?? "V1"); }}>{t("removeVersion")}</button>}</div>
        <Field label={t("versionName")}><input name="version-name" value={said(version.name, lang)} maxLength={80} onChange={(e) => change({ name: write(version.name, lang, e.target.value) })} /></Field>
        <Field label={t("assignment")} help={t("assignmentHelp")}><select name="version-mechanism" value={mechanism} onChange={(e) => change({ assignment: assignedBy(e.target.value), chosen: {} })}>
          {props.vocabulary.mechanisms.map((name) => <option key={name} value={name}>{name === "undeclared" ? t("undeclared") : tk("assigned_", name)}</option>)}</select></Field>
        <AssignmentDetail assignment={version.assignment} detail={(name, patch) => change({ assignment: { ...version.assignment, [name]: { ...(version.assignment[name] as object), ...patch } } })} />
        <h3>{t("filesExpected")}</h3>
        {version.files.map((file, index) => <FileExpected key={index} file={file} version={version} roles={known.roles[file.shape] ?? []}
          change={(patch) => change({ files: version.files.map((x, i) => (i === index ? { ...x, ...patch } : x)) })} remove={() => change({ files: version.files.filter((_, i) => i !== index) })} />)}
        <button type="button" data-testid="add-file" onClick={() => change({ files: [...version.files, { id: nextId("file_", version.files), shape: "register", description: "", records: [] }] })}>{t("addFile")}</button></>}</Async>
    </section>
  );
}

// ---- designs and size ----------------------------------------------------------------

/** A figure that the evaluator enters: a value or a range, and where it comes from. Without a source it does not count. */
function FigureField({ name, figure, unit, onChange }: { name: FigureName; figure: PlannedFigure | undefined; unit: "percent" | "points" | "plain"; onChange: (figure: PlannedFigure | undefined) => void }) {
  const { t, tk } = useI18n();
  const scale = unit === "percent" ? 100 : 1, shown = (n: number | undefined) => (n === undefined ? "" : String(Number((n * scale).toPrecision(6))));
  const [from, setFrom] = useState(shown(figure?.value ?? figure?.low)), [to, setTo] = useState(shown(figure?.high)), [source, setSource] = useState(figure?.source ?? "");
  const read = (text: string) => (text.trim() === "" || Number.isNaN(Number(text.replace(",", "."))) ? undefined : Number(text.replace(",", ".")) / scale);
  const tell = (a: string, b: string, where: string) => {
    const low = read(a), high = read(b);
    onChange(low === undefined || where.trim() === "" ? undefined : high === undefined || high === low ? { value: low, source: where } : { low, high, source: where });
  };
  return (
    <fieldset data-testid={`figure-${name}`}><legend>{tk("planned_", name)}</legend><small className="muted">{tk("planned_help_", name)}</small>
      <div className="row"><Field label={t(unit === "percent" ? "valuePercent" : unit === "points" ? "valuePoints" : "value")}><input name={`${name}-from`} inputMode="decimal" size={6} value={from} onChange={(e) => { setFrom(e.target.value); tell(e.target.value, to, source); }} /></Field>
        <Field label={t("upTo")}><input name={`${name}-to`} inputMode="decimal" size={6} value={to} onChange={(e) => { setTo(e.target.value); tell(from, e.target.value, source); }} /></Field>
        <Field label={t("figureSource")}><input name={`${name}-source`} value={source} maxLength={500} onChange={(e) => { setSource(e.target.value); tell(from, to, e.target.value); }} /></Field></div>
      {from !== "" && source.trim() === "" && <p className="note">{t("sayTheSource")}</p>}
    </fieldset>
  );
}

const compact = (n: number, lang: string) => n.toLocaleString(lang, { maximumSignificantDigits: n >= 100 ? 4 : 2 });
const between = (low: number, high: number, lang: "en" | "fr") => { const a = compact(low, lang), b = compact(high, lang); return a === b ? a : `${a} ${lang === "fr" ? "à" : "to"} ${b}`; };

function SizeAnswer({ found, unit }: { found: SizeFound; unit: string }) {
  const { t, tk, lang, pick } = useI18n();
  if (!found.smallest) return <p className="note" data-testid="no-figure">{pick(found.why as Localised)}</p>;
  const needed = found.needed;
  return (
    <div data-testid="size-answer"><p>{t("smallestEffect")}{t("colon")}<strong data-testid="smallest">{between(found.smallest.low, found.smallest.high, lang)} {found.kind === "share" ? t("points") : unit}</strong>
      {found.enough && <> <Badge tone={found.enough === "yes" ? "validated" : found.enough === "no" ? "rejected" : "candidate"}>{tk("enough_", found.enough)}</Badge></>}</p>
      {needed && found.enough !== "yes" && <p>{t("sizeNeeded")}{t("colon")}{Object.keys(needed.high).map((k) => `${between(needed.low[k] ?? 0, needed.high[k] ?? 0, lang)} ${tk("needed_", k)}`).join("; ")}</p>}
      {found.notes.length > 0 && <ul className="muted">{found.notes.map((note) => <li key={note.en}>{pick(note)}</li>)}</ul>}</div>
  );
}

/** Which figures an outcome calls for, from what the version says of the file and of the assignment. */
const figuresFor = (kind: string, file: ExpectedFile | undefined, version: PlanningVersion): FigureName[] => {
  const detail = { ...(version.assignment.randomisation as object), ...(version.assignment.threshold as object) } as { compliance?: string };
  const twice = file?.records.some((r) => r.role === "outcome" && r.when === "both"), panel = PANELS.includes(file?.shape ?? "");
  return [kind === "share" ? "level" : "spread", "matters", ...(detail.compliance === "partial" ? ["take_up" as const] : []), "loss",
    ...(file?.groups_inside != null ? ["alike_in_group" as const] : []), ...(panel || twice ? ["alike_next" as const] : []), ...(panel ? ["alike_far" as const] : [])];
};

export function DesignsStep(props: Props) {
  const { t, tk, pick } = useI18n();
  const { planning, version, choose, change } = useVersion(props);
  const [state, setState] = useState<PlanningState | null>(null);
  const [error, setError] = useState("");
  const [behind, setBehind] = useState(false);
  const work = async (content: DraftContent) => {
    setError("");
    try { await props.save(content); setState(await api.planning(props.draft)); setBehind(false); } catch (caught) { setError((caught as Error).message); }
  };
  useEffect(() => { void work(props.content); }, []);  // eslint-disable-line react-hooks/exhaustive-deps
  const found = state?.versions.find((v) => v.id === version.id)?.advice;
  const framework = (props.content.evaluation ?? {}) as Framework;
  const outcomes = (framework.indicators ?? []).filter((i) => version.files.some((f) => f.id === i.dataset));
  const design = (id: string) => found?.designs.find((d) => d.design === id);
  const pickDesign = (question: string, id: string) => {
    const { [question]: _, ...others } = version.chosen;
    const next = { ...version, chosen: id ? { ...others, [question]: id } : others };
    void work({ ...props.content, planning: { ...planning, versions: planning.versions.map((v) => (v.id === version.id ? next : v)) } });
  };
  const size = (indicator: string, patch: Partial<PlannedSize>) => {
    const now = version.sizes.find((s) => s.indicator === indicator) ?? { indicator, kind: "share" as const };
    change({ sizes: [...version.sizes.filter((s) => s.indicator !== indicator), { ...now, ...patch }] }); setBehind(true);
  };
  return (
    <section className="card" data-testid="step-designs"><h2>{t("step_designs")}</h2><p className="muted">{t("designsHelp")}</p>
      <VersionTabs planning={planning} version={version} choose={choose} />
      {error && <p className="error" role="alert" data-testid="planning-error">{error}</p>}
      {found && <>
        <h3>{t("designByQuestion")}</h3><p className="muted">{pick(found.if)}{t("colon")}</p>
        {found.questions.length === 0 && <p className="empty">{t("noQuestionYet")}</p>}
        {found.questions.map((q) => {
          const mine = version.chosen[q.question] ?? "", said_ = design(mine);
          return (
            <article key={q.question} className="card nested" data-testid={`planned-${q.question}`}><p><strong>{q.question}.</strong> {pick(q.text)}</p>
              {q.feasible.length === 0 ? <p>{q.answerable ? t("onLinks") : <Badge tone="rejected">{t("noDesign")}</Badge>}</p> : <Field label={t("designChosen")}><select name={`design-${q.question}`} value={mine} onChange={(e) => pickDesign(q.question, e.target.value)}><option value="">{t("choose")}</option>
                {q.feasible.map((d) => <option key={d.design} value={d.design}>{pick(design(d.design)?.title)} ({tk("verdict_", d.verdict)})</option>)}</select></Field>}
              {said_ && <><p><Badge tone={TONE[said_.verdict] ?? "neutral"}>{tk("verdict_", said_.verdict)}</Badge> {pick(said_.reason)}</p>
                {said_.conditions.length > 0 && <ul>{said_.conditions.map((c) => <li key={c.row}>{pick(c.text)} {c.time.en && <em>{pick(c.time as Localised)}</em>}</li>)}</ul>}</>}
              {found.sizes.filter((s) => s.question === q.question && s.design === mine).map((s) => {
                const indicator = framework.indicators?.find((i) => i.id === s.indicator);
                return <div key={s.indicator}><p className="muted">{pick(indicator?.label) || s.indicator}</p><SizeAnswer found={s} unit={indicator?.unit ?? ""} /></div>; })}
              {q.not_feasible.length > 0 && <details><summary>{t("notFeasibleDesigns", { n: q.not_feasible.length })}</summary><ul>{q.not_feasible.map((d) => (
                <li key={d.design}><strong>{pick(design(d.design)?.title)}</strong>{t("colon")}{pick(d.reason)} {d.remedy.en && pick(d.remedy as Localised)} {d.time.en && <em>{pick(d.time as Localised)}</em>}</li>))}</ul></details>}
            </article>);
        })}
        <h3>{t("sizeOfStudy")}</h3><p className="muted">{t("sizeHelp")}</p>
        {outcomes.length === 0 && <p className="empty">{t("noOutcomeExpected")}</p>}
        {outcomes.map((indicator) => {
          const now = version.sizes.find((s) => s.indicator === indicator.id), kind = now?.kind ?? "share", file = version.files.find((f) => f.id === indicator.dataset);
          return (
            <article key={`${version.id}-${indicator.id}`} className="card nested" data-testid={`size-${indicator.id}`}><p><strong>{indicator.id}.</strong> {pick(indicator.label) || indicator.variable}</p>
              <Field label={t("outcomeIs")}><select name={`kind-${indicator.id}`} value={kind} onChange={(e) => size(indicator.id, { kind: e.target.value as "mean" | "share" })}><option value="share">{t("aShare")}</option><option value="mean">{t("aMean")}</option></select></Field>
              {figuresFor(kind, file, version).map((name) => <FigureField key={`${name}-${kind}`} name={name} figure={now?.[name]} unit={["level", "take_up", "loss"].includes(name) ? "percent" : name === "matters" && kind === "share" ? "points" : "plain"} onChange={(figure) => size(indicator.id, { [name]: figure })} />)}
            </article>);
        })}
        <div className="actions"><button type="button" className={behind ? "primary" : ""} data-testid="work-out" onClick={() => void work(props.content)}>{t("workOut")}</button>{behind && <span className="muted">{t("notWorkedOut")}</span>}</div></>}
    </section>
  );
}

// ---- the protocol --------------------------------------------------------------------

const DOCUMENTS = ["html", "docx", "pdf"];

function Downloads({ draft, which, pdf }: { draft: number; which: string; pdf: boolean }) {
  return <>{(["en", "fr"] as const).map((lang) => <span key={lang} className="documents">{lang.toUpperCase()} {DOCUMENTS.filter((kind) => pdf || kind !== "pdf").map((kind) => (
    <a key={kind} className="button" href={`/api/drafts/${draft}/protocol/${which}/protocol_${lang}.${kind}`} data-testid={`get-${which}-${lang}-${kind}`} download>{kind.toUpperCase()}</a>))}</span>)}</>;
}

export function ProtocolStep(props: Props) {
  const { t, tk, lang, pick, date } = useI18n();
  const { planning, put } = useVersion(props);
  const [words] = useLoad(api.planningWords, []);
  const [state, setState] = useState<PlanningState | null>(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const pdf = words.state === "ready" && words.data.pdf;
  const work = async (first?: () => Promise<unknown>) => {
    setError("");
    try { await props.save(props.content); await first?.(); setState(await api.planning(props.draft)); } catch (caught) { setError((caught as Error).message); }
  };
  useEffect(() => { void work(); }, [planning.retained]);  // eslint-disable-line react-hooks/exhaustive-deps
  const retain = (id: string) => {
    const version = planning.versions.find((v) => v.id === id);
    props.set({ ...props.content, planning: { ...planning, retained: id }, policy: { ...props.content.policy, ...(version ? { assignment: version.assignment } : {}) } });
  };
  const asked = state?.versions.find((v) => v.id === state.retained)?.data ?? [];
  const blocked = state?.open.some((o) => o.blocking) ?? true, seals = state?.seals ?? [];
  return (
    <section className="card form wide" data-testid="step-protocol"><h2>{t("step_protocol")}</h2><p className="muted">{t("protocolHelp")}</p>
      <Field label={t("versionRetained")}><select name="retained" value={planning.retained} onChange={(e) => retain(e.target.value)}><option value="">{t("choose")}</option>
        {planning.versions.map((v) => <option key={v.id} value={v.id}>{called(v, lang)}</option>)}</select></Field>
      {asked.length > 0 && <><h3>{t("dataToAsk")}</h3>{asked.map((file) => <div key={file.file} data-testid="to-ask"><p><strong>{file.description || file.file}</strong>{file.holder && ` · ${file.holder}`}</p>
        {file.records.length > 0 && <div className="table-wrap"><table><thead><tr><th>{t("willRecord")}</th><th>{t("role")}</th><th>{t("moment")}</th><th>{t("failsWithout")}</th></tr></thead>
          <tbody>{file.records.map((r) => <tr key={r.name}><td>{r.label.en ? pick(r.label as Localised) : r.name}</td><td>{tk("role_of_", r.role)}</td><td>{tk("when_", r.when)}</td><td>{r.fails.join(", ") || "–"}</td></tr>)}</tbody></table></div>}
        {file.missing.map((gap, i) => <p key={i} className="note">{t("missingFrom", { questions: gap.questions.join(", ") })} {gap.roles.map((r) => tk("role_of_", r)).join(lang === "fr" ? " ou " : " or ")}</p>)}</div>)}</>}
      <Lines title={t("calendar")} testid="calendar" items={planning.calendar} add={t("addStage")} onChange={(calendar) => put({ calendar })} make={() => ({ when: "", text: { en: "" } })}>
        {(item, change) => <><input aria-label={t("when")} placeholder={t("when")} size={12} maxLength={100} value={item.when} onChange={(e) => change({ when: e.target.value })} />
          <input aria-label={t("inWords")} placeholder={t("inWords")} value={said(item.text, lang)} onChange={(e) => change({ text: write(item.text, lang, e.target.value) })} /></>}</Lines>
      <Field label={t("dataProtection")} help={t("dataProtectionHelp")}><textarea name="protection" rows={3} maxLength={4000} value={said(planning.protection as Localised, lang)} onChange={(e) => put({ protection: e.target.value ? write(planning.protection as Localised, lang, e.target.value) : {} })} /></Field>
      <Field label={t("ethicsText")}><textarea name="ethics" rows={2} maxLength={4000} value={said(planning.ethics as Localised, lang)} onChange={(e) => put({ ethics: e.target.value ? write(planning.ethics as Localised, lang, e.target.value) : {} })} /></Field>
      <div className="actions"><button type="button" data-testid="read-protocol" onClick={() => void work()}>{t("saveAndCheck")}</button></div>
      {error && <p className="error" role="alert" data-testid="planning-error">{error}</p>}
      {state && <>
        {state.open.length > 0 && <><h3>{t("stillOpen")}</h3><ul data-testid="open-points">{state.open.map((o, i) => <li key={i}>{o.about && <strong>{o.about}: </strong>}{pick(o.text)} {o.blocking && <Badge tone="rejected">{t("beforeSealing")}</Badge>}</li>)}</ul></>}
        <h3>{t("theDocument")}</h3>
        <p data-testid="draft-documents">{t("asItStands")} <Downloads draft={props.draft} which="draft" pdf={pdf} /></p>
        {seals.map((s) => <p key={s.number} data-testid={`seal-${s.number}`}><Badge tone="validated">{t("sealedNumber", { n: s.number })}</Badge> {date(s.at)}, {s.by}{s.reason && ` · ${s.reason}`} <Downloads draft={props.draft} which={String(s.number)} pdf={pdf} /><br /><small className="muted">{s.hash}</small></p>)}
        {props.study === null && <>
          {seals.length > 0 && state.changed && <Field label={t("amendmentReason")}><input name="seal-reason" value={reason} maxLength={2000} onChange={(e) => setReason(e.target.value)} /></Field>}
          <p className="muted">{t("sealHelp")}</p>
          <div className="actions"><button type="button" className="primary" data-testid="seal" disabled={blocked || !state.changed || (seals.length > 0 && !reason.trim())}
            onClick={() => void work(async () => { await api.sealProtocol(props.draft, reason); setReason(""); })}>{t(seals.length ? "sealAmendment" : "sealProtocol")}</button></div>
          {!props.content.tables && <><h3>{t("dataArrived")}</h3><p className="muted">{t("dataArrivedHelp")}</p>
            <div className="actions"><button type="button" data-testid="data-arrived" onClick={() => void props.save({ ...props.content, tables: [] })}>{t("addTheFiles")}</button></div></>}</>}</>}
    </section>
  );
}

// ---- once the data are there ---------------------------------------------------------

/** In a study that had a protocol: what it expected, and what came. */
export function SinceProtocolCard({ run }: { run: number }) {
  const [loaded] = useLoad(() => api.sinceProtocol(run), [run]);
  return loaded.state === "ready" && loaded.data.seal ? <Since found={loaded.data} /> : null;
}

function Since({ found }: { found: SinceProtocol }) {
  const { t, tk, lang, pick, date } = useI18n();
  const seal = found.seal, compared = found.compared;
  if (!seal || !compared) return null;
  const rows = compared.files.flatMap((f) => (f.arrived ? f.rows.map((r) => ({ ...r, file: f.description || f.file })) : [{ file: f.description || f.file, what: "", expected: 0, found: t("notArrived"), same: false }]));
  const effect = (value: number | null, kind: string) => (value === null ? "–" : `${compact(value, lang)}${kind === "share" ? ` ${t("points")}` : ""}`);
  return (
    <section className="card" data-testid="since-protocol"><h2>{t("sinceProtocol")}</h2>
      <p className="muted">{t("sealedNumber", { n: seal.number })} · {date(seal.at)} · {seal.by}</p>
      {(found.history ?? []).filter((h) => h.parent).map((h) => <p key={h.number}>{t("amendedOn", { when: date(h.at) })} {h.reason}</p>)}
      {rows.length > 0 && <div className="table-wrap"><table><thead><tr><th>{t("file")}</th><th>{t("figure")}</th><th>{t("asExpected")}</th><th>{t("asFound")}</th></tr></thead>
        <tbody>{rows.map((r, i) => <tr key={i}><td>{r.file}</td><td>{r.what && tk("needed_", r.what)}</td><td>{r.what ? compact(r.expected, lang) : "–"}</td><td>{typeof r.found === "number" ? r.found.toLocaleString(lang) : r.found}</td></tr>)}</tbody></table></div>}
      {compared.designs.length > 0 && <div className="table-wrap"><table><thead><tr><th>{t("evaluationQuestion")}</th><th>{t("designChosen")}</th><th>{t("asExpected")}</th><th>{t("asFound")}</th><th>{t("smallestEffect")} · {t("asExpected")}</th><th>{t("asFound")}</th></tr></thead>
        <tbody>{compared.designs.map((d) => <tr key={d.question}><td>{d.question}</td><td>{pick(d.title)}</td><td>{tk("verdict_", d.expected)}</td><td>{tk("verdict_", d.found)} {d.found === "N" && d.reason.en && pick(d.reason as Localised)}</td>
          <td>{d.smallest ? `${between(d.smallest.low, d.smallest.high, lang)}${d.kind === "share" ? ` ${t("points")}` : ""}` : "–"}</td><td>{effect(d.smallest_found, d.kind)}</td></tr>)}</tbody></table></div>}
      {compared.locked && (compared.analyses.length === 0 ? <p>{t("planAsProtocol")}</p> : <ul>{compared.analyses.map((a, i) => <li key={i}>{a.question}: {tk("analysis_", a.what)}{a.fields.length > 0 && ` (${a.fields.map((f) => tk("entry_", f)).join(", ")})`}</li>)}</ul>)}
    </section>
  );
}
