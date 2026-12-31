// Creation of a study without writing a file: policy, files, columns, questions, then a check on the data.
import { useState, type ReactNode } from "react";
import { api, type ColumnInfo, type DraftColumn, type DraftContent, type DraftTable, type FileInfo, type Lang, type Localised, type Proposal, type Vocabulary } from "./api";
import { useI18n } from "./i18n";
import { DesignsStep, ExpectedStep, ProtocolStep } from "./Planning";
import { RuleEditor, type RuleTree } from "./rules";
import { Async, Badge, DataTable, useLoad } from "./ui";

const WITH_DATA = ["policy", "files", "columns", "questions", "check"] as const, PLANNED = ["policy", "expected", "questions", "designs", "protocol"] as const;
type Step = (typeof WITH_DATA)[number] | (typeof PLANNED)[number];
/** A planned study has its own steps, until its data arrive: the usual ones then follow. */
const stepsOf = (content: DraftContent): readonly Step[] => !content.planning ? WITH_DATA : content.tables ? [...PLANNED, "files", "columns", "check"] : PLANNED;
const SHAPES = ["register", "linked", "unit_panel", "place_panel", "time_series", "survey", "contributions"] as const;
const PERIODIC = ["unit_panel", "place_panel", "time_series"];
// When a column was recorded, for the roles that leave no doubt.
const MOMENT: Record<string, string> = { covariate: "before", equity_dimension: "before", stratum: "before", running_variable: "before", treatment: "policy", treatment_received: "policy", outcome: "after" };
// Whom a policy covers, for the assignments that are not decided unit by unit.
const LEVEL: Record<string, string> = { place_based: "place", universal: "everyone" };
const PERIODS = ["year", "quarter", "month", "week", "day"];
type Policy = Record<string, unknown> & {
  title?: Localised; summary?: Localised; kind?: string; timing?: { announced?: string; start?: string; end?: string };
  assignment?: Record<string, unknown> & { mechanism?: string }; applies_to?: { level: string; eligibility?: { text?: Localised; rule?: RuleTree } };
  objectives?: { id: string; text: Localised }[]; intended_outcomes?: { id: string; text: Localised; direction: string }[];
};
export interface Common { content: DraftContent; set: (next: DraftContent) => void; vocabulary: Vocabulary; draft: number; files: FileInfo[]; reload: () => void }

export const Field = ({ label, children, help }: { label: string; children: ReactNode; help?: string }) =>
  <label>{label}{children}{help && <small>{help}</small>}</label>;

/** A list of short declarations, one line each, that can be added and removed. */
export function Lines<T>({ title, items, make, add, onChange, children, testid }:
  { title: string; items: T[]; make: () => T; add: string; onChange: (items: T[]) => void; children: (item: T, change: (patch: Partial<T>) => void) => ReactNode; testid?: string }) {
  const { t } = useI18n();
  return (
    <fieldset data-testid={testid}><legend>{title}</legend>
      {items.map((item, index) => (
        <div key={index} className="row">
          {children(item, (patch) => onChange(items.map((x, i) => (i === index ? { ...x, ...patch } : x))))}
          <button type="button" onClick={() => onChange(items.filter((_, i) => i !== index))}>{t("remove")}</button>
        </div>))}
      <button type="button" onClick={() => onChange([...items, make()])}>{add}</button>
    </fieldset>
  );
}

/** What a field shows: the text in the language of the interface, or the English one. */
export const said = (text: Localised | undefined, lang: Lang): string => text?.[lang] ?? text?.en ?? "";

/** English is always there. A text written in French first stands for both until English is written. */
export const write = (text: Localised | undefined, lang: Lang, value: string): Localised => {
  const borrowed = text?.fr !== undefined && text.en === text.fr;
  if (lang === "en") return borrowed || text?.fr === undefined ? { en: value } : { en: value, fr: text.fr };
  return { en: text?.en && !borrowed ? text.en : value, fr: value };
};

export const nextId = (prefix: string, items: { id: string }[]) => {
  let number = items.length + 1;
  while (items.some((item) => item.id === `${prefix}${number}`)) number += 1;
  return `${prefix}${number}`;
};

/** What is asked of each way of deciding who receives the policy. */
export const assignedBy = (next: string): Record<string, unknown> & { mechanism: string } => ({ mechanism: next,
  ...(next === "randomised" ? { randomisation: { level: "unit", compliance: "full" } } : {}),
  ...(next === "threshold" ? { threshold: { running_variable: "", cutoff: 0, side: "below" } } : {}),
  ...(next === "phased_rollout" ? { rollout: { level: "place", order_decided_by: "unknown" } } : {}) });

export function AssignmentDetail({ assignment, detail }: { assignment: Record<string, unknown> & { mechanism?: string }; detail: (name: string, patch: Record<string, unknown>) => void }) {
  const { t, tk } = useI18n();
  const mechanism = assignment.mechanism ?? "undeclared";
  const threshold = (assignment.threshold ?? {}) as { running_variable?: string; cutoff?: number; side?: string; compliance?: string };
  const lottery = (assignment.randomisation ?? {}) as { level?: string; compliance?: string };
  const rollout = (assignment.rollout ?? {}) as { level?: string; order_decided_by?: string };
  return (
    <>
      {mechanism === "randomised" && <div className="row">
        <Field label={t("drawnBy")}><select value={lottery.level} onChange={(e) => detail("randomisation", { level: e.target.value })}><option value="unit">{t("unitByUnit")}</option><option value="cluster">{t("byGroup")}</option></select></Field>
        <Field label={t("compliance")}><select value={lottery.compliance} onChange={(e) => detail("randomisation", { compliance: e.target.value })}><option value="full">{t("complianceFull")}</option><option value="partial">{t("compliancePartial")}</option></select></Field></div>}
      {mechanism === "threshold" && <div className="row">
        <Field label={t("runningVariable")}><input list="variables" value={threshold.running_variable ?? ""} onChange={(e) => detail("threshold", { running_variable: e.target.value })} /></Field>
        <Field label={t("cutoff")}><input inputMode="decimal" defaultValue={threshold.cutoff ?? ""} onBlur={(e) => detail("threshold", { cutoff: Number(e.target.value) })} /></Field>
        <Field label={t("entitledSide")}><select value={threshold.side} onChange={(e) => detail("threshold", { side: e.target.value })}><option value="below">{t("below")}</option><option value="above">{t("above")}</option></select></Field>
        <Field label={t("ruleRespected")}><select value={threshold.compliance ?? "full"} onChange={(e) => detail("threshold", { compliance: e.target.value })}><option value="full">{t("complianceFull")}</option><option value="partial">{t("compliancePartial")}</option></select></Field></div>}
      {mechanism === "phased_rollout" && <div className="row"><Field label={t("phasedBy")}><select value={rollout.level} onChange={(e) => detail("rollout", { level: e.target.value })}>
        <option value="place">{t("placeByPlace")}</option><option value="unit">{t("unitByUnit")}</option></select></Field><Field label={t("orderDecided")}><select value={rollout.order_decided_by} onChange={(e) => detail("rollout", { order_decided_by: e.target.value })}>
        {["lottery", "criteria", "convenience", "unknown"].map((name) => <option key={name} value={name}>{tk("order_", name)}</option>)}</select></Field></div>}
    </>
  );
}

// ---- 1. the policy -------------------------------------------------------------------

function PolicyStep({ content, set, vocabulary, draft }: Common) {
  const { t, tk, lang } = useI18n();
  const policy = (content.policy ?? {}) as Policy;
  const [text, setText] = useState("");
  const [proposals, setProposals] = useState<Proposal[] | null>(null);
  const [error, setError] = useState("");
  const put = (patch: Partial<Policy>) => set({ ...content, policy: { ...policy, ...patch } });
  const timing = policy.timing ?? {}, assignment = policy.assignment ?? {};
  const mechanism = assignment.mechanism ?? "undeclared";
  const assign = (next: string) => put({ ...(policy.applies_to ? { applies_to: { ...policy.applies_to, level: LEVEL[next] ?? "unit" } } : {}), assignment: assignedBy(next) });
  const detail = (name: string, patch: Record<string, unknown>) =>
    put({ assignment: { ...assignment, [name]: { ...(assignment[name] as object), ...patch } } });
  const accept = (item: Proposal) => {
    if (item.field === "kind") put({ kind: item.value });
    else if (item.field === "assignment.mechanism") assign(item.value);
    else if (item.field.startsWith("timing.")) put({ timing: { ...timing, [item.field.slice(7)]: item.value } });
    else if (item.field === "summary") put({ summary: write(undefined, lang, item.value) });
    else if (item.field === "objective") put({ objectives: [...(policy.objectives ?? []), { id: nextId("O", policy.objectives ?? []), text: write(undefined, lang, item.value) }] });
    else if (item.field === "threshold.cutoff") put({ assignment: { mechanism: "threshold", threshold: { running_variable: "", side: "below", ...(assignment.threshold as object), cutoff: Number(item.value) } } });
    setProposals((now) => now?.filter((x) => x !== item) ?? null);
  };
  return (
    <section className="card form" data-testid="step-policy">
      <h2>{t("step_policy")}</h2><p className="muted">{t("policyHelp")}</p>
      {vocabulary.llm && <details><summary>{t("pasteText")}</summary>
        <Field label={t("policyText")}><textarea rows={5} value={text} maxLength={60000} data-testid="policy-text" onChange={(e) => setText(e.target.value)} /></Field>
        <button type="button" disabled={text.length < 20} data-testid="read-text" onClick={async () => {
          setError("");
          try { const found = await api.readPolicy(draft, text, lang); setProposals(found.proposals); setError(found.reason); } catch (caught) { setError((caught as Error).message); }
        }}>{t("readText")}</button>
        {error && <p className="error" role="alert">{error}</p>}
        {proposals && (proposals.length === 0 ? <p className="muted">{t("noProposal")}</p> : <ul className="plain" data-testid="proposals">{proposals.map((item) => (
          <li key={item.field}><strong>{tk("intake_", item.field)}</strong>{t("colon")}{item.value} <span className="muted">“{item.span}”</span>{" "}
            <button type="button" onClick={() => accept(item)}>{t("accept")}</button></li>))}</ul>)}
      </details>}
      <Field label={t("policyName")}><input name="policy-title" value={said(policy.title, lang)} maxLength={200} onChange={(e) => put({ title: write(policy.title, lang, e.target.value) })} /></Field>
      <Field label={t("policySummary")}><textarea rows={3} value={said(policy.summary, lang)} maxLength={2000} onChange={(e) => put({ summary: write(policy.summary, lang, e.target.value) })} /></Field>
      <Field label={t("policyKind")}><select name="kind" value={policy.kind ?? "undeclared"} onChange={(e) => put({ kind: e.target.value })}>
        {vocabulary.kinds.map((name) => <option key={name} value={name}>{name === "undeclared" ? t("undeclared") : tk("policy_", name)}</option>)}</select></Field>
      <div className="row">{(["announced", "start", "end"] as const).map((name) => (
        <Field key={name} label={t(name === "announced" ? "announced" : name === "start" ? "startDate" : "endDate")}>
          <input type="date" name={name} value={timing[name] ?? ""} onChange={(e) => { const next = { ...timing, [name]: e.target.value }; if (!e.target.value) delete next[name]; put({ timing: next }); }} /></Field>))}</div>
      <Field label={t("policyCovers")}><input name="covers" value={said(policy.applies_to?.eligibility?.text, lang)} maxLength={600}
        onChange={(e) => put({ applies_to: { level: LEVEL[mechanism] ?? "unit", eligibility: { ...policy.applies_to?.eligibility, text: write(policy.applies_to?.eligibility?.text, lang, e.target.value) } } })} /></Field>
      {content.planning && !content.tables && <p className="note">{t("assignedByVersion")}</p>}
      {(!content.planning || content.tables) && <><Field label={t("assignment")} help={t("assignmentHelp")}><select name="mechanism" value={mechanism} onChange={(e) => assign(e.target.value)}>
        {vocabulary.mechanisms.map((name) => <option key={name} value={name}>{name === "undeclared" ? t("undeclared") : tk("assigned_", name)}</option>)}</select></Field>
      <AssignmentDetail assignment={assignment} detail={detail} /></>}
      <datalist id="variables">{(content.tables ?? []).flatMap((table) => table.columns).filter((c) => c.use).map((c) => <option key={c.name} value={c.name} />)}</datalist>
      <Lines title={t("objectives")} items={policy.objectives ?? []} add={t("addObjective")} onChange={(objectives) => put({ objectives })}
        make={() => ({ id: nextId("O", policy.objectives ?? []), text: { en: "" } })}>
        {(item, change) => <input aria-label={t("objectives")} value={said(item.text, lang)} onChange={(e) => change({ text: write(item.text, lang, e.target.value) })} />}</Lines>
      <Lines title={t("expected")} items={policy.intended_outcomes ?? []} add={t("addExpected")} onChange={(intended_outcomes) => put({ intended_outcomes })}
        make={() => ({ id: nextId("Y", policy.intended_outcomes ?? []), text: { en: "" }, direction: "increase" })}>
        {(item, change) => <><input aria-label={t("expected")} value={said(item.text, lang)} onChange={(e) => change({ text: write(item.text, lang, e.target.value) })} />
          <select aria-label={t("direction")} value={item.direction} onChange={(e) => change({ direction: e.target.value })}><option value="increase">{t("increase")}</option><option value="decrease">{t("decrease")}</option></select></>}</Lines>
    </section>
  );
}

// ---- 2. the files --------------------------------------------------------------------

const slug = (name: string) => name.replace(/\.[a-z]+$/, "").toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").replace(/^(\d)/, "f_$1").slice(0, 40) || "file";

function FilesStep({ content, set, vocabulary, draft, files, reload }: Common) {
  const { t, tk, num, lang } = useI18n();
  const [error, setError] = useState("");
  const [sheets, setSheets] = useState<Record<string, string[]>>({});
  const tables = content.tables ?? [], documents = content.documents ?? [];
  const send = async (chosen: FileList | null) => {
    setError("");
    for (const file of Array.from(chosen ?? [])) {
      try { await api.uploadFile(draft, file); } catch (caught) { setError((caught as Error).message); break; }
    }
    reload();
  };
  const declare = async (file: FileInfo, shape: string) => {
    const others = tables.filter((table) => table.file !== file.name);
    if (!shape) return set({ ...content, tables: others });
    const now = tables.find((table) => table.file === file.name);
    set({ ...content, tables: [...others, { ...(now ?? { id: slug(file.name), file: file.name, columns: [] }), shape }] });
    if (file.name.endsWith(".xlsx") && !sheets[file.name]) {
      try { const found = await api.sheets(draft, file.name); setSheets((s) => ({ ...s, [file.name]: found.sheets })); } catch (caught) { setError((caught as Error).message); }
    }
  };
  const change = (name: string, patch: Partial<DraftTable>) => set({ ...content, tables: tables.map((table) => (table.file === name ? { ...table, ...patch } : table)) });
  return (
    <section className="card" data-testid="step-files">
      <h2>{t("step_files")}</h2><p className="muted">{t("filesHelp")}</p>
      {vocabulary.uploads ? <label>{t("sendFiles")}<input type="file" multiple accept=".csv,.xlsx,.xls,.dta,.sav,.parquet,.pdf,.docx,.html,.htm,.txt" data-testid="send-files"
        onChange={(e) => { void send(e.target.files); }} /><small>{t("sentFormats")} {t("uploadWarning")}</small></label> : <p className="note">{t("uploadsOff")}</p>}
      {error && <p className="error" role="alert">{error}</p>}
      {files.map((file) => {
        const table = tables.find((x) => x.file === file.name);
        return (
          <article key={file.name} className="card nested" data-testid="file" data-name={file.name}>
            <header className="card-head"><div><strong dir="ltr">{file.name}</strong> <span className="muted">{num(Math.ceil(file.size / 1024), 0)} kB</span></div>
              <button type="button" onClick={async () => { await api.deleteFile(draft, file.name); set({ ...content, tables: tables.filter((x) => x.file !== file.name), documents: documents.filter((x) => x !== file.name) }); reload(); }}>{t("delete")}</button></header>
            {file.kind === "text" ? (<>
              <label className="inline"><input type="checkbox" checked={documents.includes(file.name)} onChange={(e) => set({ ...content, documents: e.target.checked ? [...documents, file.name] : documents.filter((x) => x !== file.name) })} />{t("policyDocument")}</label>
              {file.name.endsWith(".txt") && <label className="inline"><input type="checkbox" checked={content.names === file.name} onChange={(e) => set({ ...content, names: e.target.checked ? file.name : "" })} />{t("listOfNames")}</label>}</>)
              : (<div className="row">
                <Field label={t("whatIsARow")}><select value={table?.shape ?? ""} data-testid="shape" onChange={(e) => void declare(file, e.target.value)}>
                  <option value="">{t("notUsed")}</option>{SHAPES.map((name) => <option key={name} value={name}>{tk("shape_", name)}</option>)}</select></Field>
                {table && <>
                  <Field label={t("studyName")}><input value={table.id} pattern="[a-z][a-z0-9_]*" maxLength={50} onChange={(e) => change(file.name, { id: e.target.value })} /></Field>
                  {(sheets[file.name]?.length ?? 0) > 1 && <Field label={t("sheet")}><select value={table.sheet ?? ""} onChange={(e) => change(file.name, { sheet: e.target.value || null, columns: [] })}>
                    {sheets[file.name]?.map((name, i) => <option key={name} value={i === 0 ? "" : name}>{name}</option>)}</select></Field>}
                  <Field label={t("linesAbove")}><input inputMode="numeric" value={table.skip_rows ?? 0} size={4} onChange={(e) => change(file.name, { skip_rows: Number(e.target.value.replace(/\D/g, "")), columns: [] })} /></Field>
                  <Field label={t("description")}><input value={table.description ?? ""} maxLength={300} onChange={(e) => change(file.name, { description: e.target.value })} /></Field>
                  {["register", "unit_panel", "place_panel", "survey"].includes(table.shape) && <>
                    <Field label={t("calledWhat")}><input value={said(table.entity, lang)} maxLength={80} onChange={(e) => change(file.name, { entity: write(table.entity, lang, e.target.value) })} /></Field>
                    {table.shape !== "place_panel" && <Field label={t("rowsAre")}><select value={table.entity_kind ?? "organisation"} onChange={(e) => change(file.name, { entity_kind: e.target.value })}>
                      {["person", "organisation", "place"].map((name) => <option key={name} value={name}>{tk("entity_", name)}</option>)}</select></Field>}</>}
                  {["unit_panel", "place_panel", "time_series"].includes(table.shape) && <Field label={t("frequency")}><select value={table.frequency ?? ""} data-testid="frequency" onChange={(e) => change(file.name, { frequency: e.target.value || null })}>
                    <option value="">{t("choose")}</option>{PERIODS.map((name) => <option key={name} value={name}>{tk("period_", name)}</option>)}</select></Field>}
                  {["place_panel", "time_series"].includes(table.shape) && <Field label={t("publication")} help={t("publicationHelp")}><input value={table.publication ?? ""} maxLength={300} onChange={(e) => change(file.name, { publication: e.target.value })} /></Field>}</>}
              </div>)}
          </article>);
      })}
    </section>
  );
}

// ---- 3. the columns ------------------------------------------------------------------

function TableColumns({ table, content, set, vocabulary, draft }: Common & { table: DraftTable }) {
  const { t, tk, num } = useI18n();
  const [info, setInfo] = useState<ColumnInfo[] | null>(null);
  const [unread, setUnread] = useState<{ header: string; reason: string }[]>([]);
  const [values, setValues] = useState<Record<string, { shown: boolean; values?: { value: string; rows: number }[]; quartiles?: number[]; others?: number }>>({});
  const [advice, setAdvice] = useState<Record<string, { role: string; when: string }>>({});
  const [error, setError] = useState("");
  const [step, setStep] = useState("");
  const change = (patch: Partial<DraftTable>) => set({ ...content, tables: (content.tables ?? []).map((x) => (x.id === table.id ? { ...x, ...patch } : x)) });
  const column = (name: string, patch: Partial<DraftColumn>) => change({ columns: table.columns.map((c) => (c.header === name ? { ...c, ...patch } : c)) });
  const where = { sheet: table.sheet ?? null, skip_rows: table.skip_rows ?? 0 };
  const tryTo = async (work: () => Promise<void>) => { setError(""); try { await work(); } catch (caught) { setError((caught as Error).message); } };
  const read = () => tryTo(async () => {
    const found = await api.columns(draft, table.file, where);
    setInfo(found.columns); setUnread(found.unread);
    change({ separator: found.separator, decimal: found.decimal, encoding: found.encoding,
      columns: found.columns.map((c) => table.columns.find((x) => x.header === c.header) ?? {
        header: c.header, name: c.name, use: c.type !== "empty", type: c.type === "empty" ? "label" : c.type, identifier: c.identifier,
        role: c.period && PERIODIC.includes(table.shape) ? "period" : "", when: "", yes: c.yes ?? "", no: c.no ?? "", description: c.label ?? "" }) });
  });
  const open = table.columns.filter((c) => c.identifier !== "direct").map((c) => c.header);
  const roles = vocabulary.roles[table.shape] ?? [];
  const dated = table.shape === "register" || table.shape === "linked";
  const unsaid = table.columns.filter((c) => c.use && c.identifier !== "direct" && !c.when);
  const register = (content.tables ?? []).find((x) => x.shape === "register");
  const link = table.link ?? { left: "", right: "", method: "exact_key", ignore_words: [] };
  const fields = vocabulary.steps[step];
  const [form, setForm] = useState<Record<string, string>>({});
  return (
    <section className="card" data-testid="table" data-table={table.id}>
      <h3>{table.id} <span className="muted">{tk("shape_", table.shape)}</span></h3>
      <div className="actions">
        <button type="button" className={table.columns.length ? "" : "primary"} onClick={read} data-testid="read-columns">{t("readColumns")}</button>
        {table.columns.length > 0 && <button type="button" onClick={() => tryTo(async () => setValues(await api.columnValues(draft, table.file, { ...where, headers: open })))} data-testid="show-values">{t("showValues")}</button>}
        {table.columns.length > 0 && vocabulary.llm && <button type="button" data-testid="suggest" onClick={() => tryTo(async () => {
          const found = await api.suggestColumns(draft, table.file, { ...where, headers: open, shape: table.shape });
          setAdvice(Object.fromEntries(found.suggestions.filter((s) => s.role).map((s) => [s.header, s]))); setError(found.reason); })}>{t("askTheModel")}</button>}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {unread.length > 0 && <p className="banner" data-testid="unread">{t("columnsUnread")} {unread.map((c) => c.header).join(", ")}</p>}
      {table.columns.length > 0 && <>
        <p className="note">{t("identifierHelp")}</p>
        <div className="table-wrap"><table className="mapping"><thead><tr><th>{t("use")}</th><th>{t("header")}</th><th>{t("identifies")}</th><th>{t("type")}</th><th>{t("studyName")}</th><th>{t("role")}</th>{dated && <th>{t("moment")}</th>}</tr></thead>
          <tbody>{table.columns.map((c) => {
            const about = info?.find((x) => x.header === c.header), seen = values[c.header], said = advice[c.header];
            return (
              <tr key={c.header} data-testid="column" data-header={c.header} className={c.use ? "" : "unused"}>
                <td><input type="checkbox" aria-label={`${t("use")} ${c.header}`} checked={c.use} onChange={(e) => column(c.header, { use: e.target.checked })} /></td>
                <td>{c.header}<br /><small className="muted">{about && <>{t("distinctValues", { n: about.distinct })}{about.empty_pct > 0 && `, ${t("emptyCells", { n: num(about.empty_pct) })}`}
                  {about.declared_missing ? <span data-testid="declared-missing">{`, ${t("declaredMissing", { n: about.declared_missing })}`}</span> : null}{about.labelled && `, ${t("codesReplaced")}`}
                  {about.codes_left ? <><br /><strong>{t("codesLeft", { n: about.codes_left })}</strong></> : null}</>}
                  {seen && (seen.shown ? <><br />{seen.quartiles?.length ? `${t("quartiles")}${t("colon")}${seen.quartiles.map((q) => num(q, 2)).join(" · ")}` : seen.values?.slice(0, 5).map((v) => `${v.value} (${v.rows})`).join(", ")}</> : <><br />{t("valuesHidden")}</>)}</small></td>
                <td><input type="checkbox" aria-label={`${t("identifies")} ${c.header}`} checked={c.identifier === "direct"} onChange={(e) => column(c.header, { identifier: e.target.checked ? "direct" : "none" })} /></td>
                <td><select aria-label={`${t("type")} ${c.header}`} value={c.type} onChange={(e) => column(c.header, { type: e.target.value })}>{["number", "yes_no", "date", "label", "text"].map((name) => <option key={name} value={name}>{tk("type_", name)}</option>)}</select>
                  {c.type === "yes_no" && (about?.type !== "yes_no" || about.yes) && <span className="row"><input size={5} aria-label={t("wordYes")} placeholder={t("wordYes")} value={c.yes} onChange={(e) => column(c.header, { yes: e.target.value })} /><input size={5} aria-label={t("wordNo")} placeholder={t("wordNo")} value={c.no} onChange={(e) => column(c.header, { no: e.target.value })} /></span>}</td>
                <td><input aria-label={`${t("studyName")} ${c.header}`} value={c.name} maxLength={50} onChange={(e) => column(c.header, { name: e.target.value })} />
                  {(c.description || about?.label) && <><br /><input aria-label={`${t("columnInWords")} ${c.header}`} placeholder={t("columnInWords")} value={c.description ?? ""} maxLength={300} data-testid="in-words" onChange={(e) => column(c.header, { description: e.target.value })} /></>}</td>
                <td><select aria-label={`${t("role")} ${c.header}`} value={c.role} onChange={(e) => column(c.header, { role: e.target.value, when: MOMENT[e.target.value] ?? c.when })}><option value="">{t("noRole")}</option>{roles.map((name) => <option key={name} value={name}>{tk("role_of_", name)}</option>)}</select>
                  {said && said.role !== c.role && <><br /><button type="button" className="link" data-testid="accept-role" onClick={() => column(c.header, { role: said.role, when: MOMENT[said.role] ?? said.when })}>{t("proposed")}{t("colon")}{tk("role_of_", said.role)}</button></>}</td>
                {dated && <td>{c.identifier !== "direct" && <select aria-label={`${t("moment")} ${c.header}`} value={c.when} onChange={(e) => column(c.header, { when: e.target.value })}><option value="">{t("toSay")}</option>{["before", "policy", "after"].map((name) => <option key={name} value={name}>{tk("when_", name)}</option>)}</select>}</td>}
              </tr>);
          })}</tbody></table></div>
        {dated && unsaid.length > 0 && <p>{t("unsaid", { n: unsaid.length })} <button type="button" data-testid="all-before" onClick={() => change({ columns: table.columns.map((c) => (unsaid.includes(c) ? { ...c, when: "before" } : c)) })}>{t("allBefore")}</button></p>}
        {table.shape === "linked" && register && <div className="row" data-testid="link">
          <Field label={t("keyInRegister", { name: register.id })}><select value={link.left} onChange={(e) => change({ link: { ...link, left: e.target.value } })}><option value="">{t("choose")}</option>{register.columns.filter((c) => c.use).map((c) => <option key={c.name}>{c.name}</option>)}</select></Field>
          <Field label={t("keyInFile")}><select value={link.right} onChange={(e) => change({ link: { ...link, right: e.target.value } })}><option value="">{t("choose")}</option>{table.columns.filter((c) => c.use).map((c) => <option key={c.name}>{c.name}</option>)}</select></Field>
          <Field label={t("howLinked")}><select value={link.method} onChange={(e) => change({ link: { ...link, method: e.target.value } })}><option value="exact_key">{t("sameKey")}</option><option value="normalised_name">{t("sameName")}</option></select></Field>
          {link.method === "normalised_name" && <Field label={t("wordsLeftOut")}><input defaultValue={link.ignore_words.join(", ")} onBlur={(e) => change({ link: { ...link, ignore_words: e.target.value.split(",").map((w) => w.trim()).filter(Boolean) } })} /></Field>}</div>}
        {table.shape !== "contributions" && <details><summary>{t("moreSteps")} ({table.steps?.length ?? 0})</summary>
          <ul className="plain">{(table.steps ?? []).map((s, i) => <li key={i}><code>{Object.entries(s).map(([k, v]) => `${k}: ${String(v)}`).join(", ")}</code>{" "}<button type="button" onClick={() => change({ steps: table.steps?.filter((_, j) => j !== i) })}>{t("remove")}</button></li>)}</ul>
          <div className="row"><select aria-label={t("moreSteps")} value={step} onChange={(e) => { setStep(e.target.value); setForm({}); }}><option value="">{t("choose")}</option>
            {["bounds", "ratio", "relative_change", "year_difference", "is_positive", "equals", "filter_rows", "copy"].map((name) => <option key={name} value={name}>{tk("do_", name)}</option>)}</select>
            {fields && Object.entries(fields.fields).filter(([name]) => name !== "checkpoint" && name !== "flag").map(([name, schema]) => (
              <Field key={name} label={tk("field_", name)}><input value={form[name] ?? ""} list={`names-${table.id}`} inputMode={schema.type === "number" ? "decimal" : undefined} onChange={(e) => setForm({ ...form, [name]: e.target.value })} /></Field>))}
            <datalist id={`names-${table.id}`}>{table.columns.filter((c) => c.use).map((c) => <option key={c.name} value={c.name} />)}</datalist>
            {fields && <button type="button" onClick={() => { change({ steps: [...(table.steps ?? []), { op: step, ...Object.fromEntries(Object.entries(form).filter(([, v]) => v !== "").map(([k, v]) => [k, fields.fields[k]?.type === "number" || (k === "value" && !Number.isNaN(Number(v))) ? Number(v) : v])) }] }); setStep(""); }}>{t("addStep")}</button>}</div></details>}
      </>}
    </section>
  );
}

function ColumnsStep(props: Common) {
  const { t } = useI18n();
  const tables = props.content.tables ?? [];
  return <div data-testid="step-columns"><h2>{t("step_columns")}</h2><p className="muted">{t("columnsHelp")}</p>
    {tables.length === 0 ? <p className="empty">{t("noTable")}</p> : tables.map((table) => <TableColumns key={table.id} table={table} {...props} />)}</div>;
}

/** Outcomes that the files expected would hold, whatever the version of the plan. */
const expectedOutcomes = (content: DraftContent) => {
  const found = new Map<string, { dataset: string; variable: string }>();
  for (const file of (content.planning?.versions ?? []).flatMap((version) => version.files))
    for (const record of file.records) if (record.role === "outcome" && record.name) found.set(`${file.id}/${record.name}`, { dataset: file.id, variable: record.name });
  return [...found.values()];
};

// ---- 4. the questions ----------------------------------------------------------------

export interface Framework {
  indicators?: { id: string; label: Localised; dataset: string; variable: string; unit: string; direction: string }[];
  questions?: { id: string; criterion: string; type: string; text: Localised; primary_outcome?: string | null }[];
  theory_of_change?: { nodes: { id: string; level: string; text: Localised }[]; links: { source: string; target: string; assumption: Localised }[]; external_factors?: { id?: string; text: Localised }[] };
}

function QuestionsStep(props: Common) {
  const { content, set, vocabulary } = props;
  const { t, tk, lang, pick } = useI18n();
  const plan = (content.evaluation ?? {}) as Framework;
  const theory = plan.theory_of_change ?? { nodes: [], links: [] };
  const put = (patch: Partial<Framework>) => set({ ...content, evaluation: { ...plan, ...patch } });
  const policy = (content.policy ?? {}) as Policy;
  const tables = content.tables ?? [];
  const outcomes = tables.flatMap((table) => table.columns.filter((c) => c.use && c.role === "outcome").map((c) => ({ dataset: table.shape === "linked" ? tables.find((x) => x.shape === "register")?.id ?? "" : table.id, variable: c.name }))).concat(content.tables ? [] : expectedOutcomes(content));
  // The words of a file for its own column are proposed as those of the indicator.
  const words = (variable: string): Localised => write({ en: "" }, lang, tables.flatMap((x) => x.columns).find((c) => c.name === variable)?.description ?? "");
  const recorded = tables.filter((x) => ["register", "linked", "survey"].includes(x.shape)).flatMap((x) => x.columns.filter((c) => c.use && c.role && c.identifier !== "direct" && !["outcome", "treatment", "treatment_received"].includes(c.role)).map((c) => c.name));
  return (
    <section className="card" data-testid="step-questions">
      <h2>{t("step_questions")}</h2><p className="muted">{t("questionsHelp")}</p>
      <Lines title={t("indicators")} testid="indicators" items={plan.indicators ?? []} add={t("addIndicator")} onChange={(indicators) => put({ indicators })}
        make={() => ({ id: nextId("IND", plan.indicators ?? []), label: words(outcomes[0]?.variable ?? ""), dataset: outcomes[0]?.dataset ?? "", variable: outcomes[0]?.variable ?? "", unit: "", direction: "increase" })}>
        {(item, change) => <><strong>{item.id}</strong>
          <select aria-label={t("variable")} value={`${item.dataset}/${item.variable}`} onChange={(e) => { const [dataset = "", variable = ""] = e.target.value.split("/"); change({ dataset, variable, ...(Object.values(item.label).some(Boolean) ? {} : { label: words(variable) }) }); }}>
            {outcomes.map((o) => <option key={`${o.dataset}/${o.variable}`} value={`${o.dataset}/${o.variable}`}>{o.dataset}: {o.variable}</option>)}</select>
          <input aria-label={t("inWords")} placeholder={t("inWords")} value={said(item.label, lang)} onChange={(e) => change({ label: write(item.label, lang, e.target.value) })} />
          <input aria-label={t("unit")} placeholder={t("unit")} size={6} value={item.unit} onChange={(e) => change({ unit: e.target.value })} />
          <select aria-label={t("direction")} value={item.direction} onChange={(e) => change({ direction: e.target.value })}>{["increase", "decrease", "none"].map((name) => <option key={name} value={name}>{t(name === "increase" ? "increase" : name === "decrease" ? "decrease" : "noDirection")}</option>)}</select></>}</Lines>
      <Lines title={t("evaluationQuestions")} testid="questions" items={plan.questions ?? []} add={t("addQuestion")} onChange={(questions) => put({ questions })}
        make={() => ({ id: nextId("EQ", plan.questions ?? []), criterion: "effectiveness", type: "effect_on_outcome", text: { en: "" }, primary_outcome: plan.indicators?.[0]?.id ?? null })}>
        {(item, change) => <><strong>{item.id}</strong>
          <input aria-label={t("evaluationQuestion")} placeholder={t("evaluationQuestion")} value={said(item.text, lang)} onChange={(e) => change({ text: write(item.text, lang, e.target.value) })} />
          <select aria-label={t("criterion")} value={item.criterion} onChange={(e) => change({ criterion: e.target.value })}>{vocabulary.criteria.map((name) => <option key={name} value={name}>{tk("crit_", name)}</option>)}</select>
          <select aria-label={t("questionType")} value={item.type} onChange={(e) => change({ type: e.target.value })}>{vocabulary.question_types.map((name) => <option key={name} value={name}>{tk("asks_", name)}</option>)}</select>
          <select aria-label={t("primaryOutcome")} value={item.primary_outcome ?? ""} onChange={(e) => change({ primary_outcome: e.target.value || null })}><option value="">{t("noneChosen")}</option>{(plan.indicators ?? []).map((i) => <option key={i.id} value={i.id}>{i.id}. {pick(i.label) || i.variable}</option>)}</select></>}</Lines>
      <Lines title={t("theoryOfChange")} testid="theory-nodes" items={theory.nodes} add={t("addNode")} onChange={(nodes) => put({ theory_of_change: { ...theory, nodes, links: theory.links.filter((l) => [l.source, l.target].every((id) => nodes.some((n) => n.id === id))) } })}
        make={() => ({ id: nextId("N", theory.nodes), level: "activity", text: { en: "" } })}>
        {(item, change) => <><strong>{item.id}</strong><select aria-label={t("level")} value={item.level} onChange={(e) => change({ level: e.target.value })}>{vocabulary.levels.map((name) => <option key={name} value={name}>{tk("level_", name)}</option>)}</select>
          <input aria-label={t("inWords")} placeholder={t("inWords")} value={said(item.text, lang)} onChange={(e) => change({ text: write(item.text, lang, e.target.value) })} /></>}</Lines>
      {theory.nodes.length > 1 && <Lines title={t("whatLeadsToWhat")} items={theory.links} add={t("addLink")} onChange={(links) => put({ theory_of_change: { ...theory, links } })}
        make={() => ({ source: theory.nodes[0]?.id ?? "", target: theory.nodes[1]?.id ?? "", assumption: {} })}>
        {(item, change) => <>{(["source", "target"] as const).map((end) => <select key={end} aria-label={t(end === "source" ? "fromNode" : "leadsTo")} value={item[end]} onChange={(e) => change({ [end]: e.target.value })}>{theory.nodes.map((n) => <option key={n.id}>{n.id}</option>)}</select>)}
          <input aria-label={t("assumption")} placeholder={t("assumption")} value={said(item.assumption, lang)} onChange={(e) => change({ assumption: e.target.value ? write(item.assumption, lang, e.target.value) : {} })} /></>}</Lines>}
      {theory.nodes.length > 0 && <Lines title={t("externalFactors")} testid="factors" items={theory.external_factors ?? []} add={t("addFactor")} onChange={(external_factors) => put({ theory_of_change: { ...theory, external_factors } })}
        make={() => ({ text: { en: "" } })}>
        {(item, change) => <input aria-label={t("factorOutside")} placeholder={t("factorOutside")} value={said(item.text, lang)} onChange={(e) => change({ text: write(item.text, lang, e.target.value) })} />}</Lines>}
      <fieldset><legend>{t("eligibilityRule")}</legend><p className="muted">{t("eligibilityHelp")}</p>
        <RuleEditor rule={policy.applies_to?.eligibility?.rule} variables={recorded} onChange={(rule) => set({ ...content, policy: { ...policy, applies_to: { level: policy.applies_to?.level ?? "unit", eligibility: { ...policy.applies_to?.eligibility, rule } } } })} /></fieldset>
      <CostsFields {...props} />
    </section>
  );
}

/** What the policy costs and what a result is worth. Nothing is supplied: every figure says where it comes from. */
interface CostItem { id: string; label: Localised; kind: string; by_year: Record<string, number>; prices?: string; source?: { text?: string } }
interface Values { discount_rate?: { value: number; source: { text: string } }; outcomes?: { outcome: string; unit: Localised; value?: { amount: { kind: "fixed"; value: number }; source: { text: string } } }[] }

const years = (text: string): Record<string, number> => Object.fromEntries(text.split(";").map((part) => part.split(":").map((x) => x.trim()))
  .filter(([year, amount]) => /^\d{4}$/.test(year ?? "") && amount && !Number.isNaN(Number(amount.replace(/\s/g, "")))).map(([year, amount]) => [year, Number((amount ?? "").replace(/\s/g, ""))]));

function CostsFields({ content, set }: Common) {
  const { t, tk, lang, pick } = useI18n();
  const policy = (content.policy ?? {}) as Policy & { costs?: { currency: string; price_year: number; items: CostItem[] } };
  const costs = policy.costs, worth = (content.economics ?? {}) as Values;
  const indicators = ((content.evaluation ?? {}) as Framework).indicators ?? [];
  const put = (patch: Partial<NonNullable<typeof costs>>) => set({ ...content, policy: { ...policy, costs: { currency: "", price_year: new Date().getFullYear(), items: [], ...costs, ...patch } } });
  const value = (patch: Values) => set({ ...content, economics: { ...worth, ...patch } });
  const rate = worth.discount_rate;
  return (
    <details data-testid="costs"><summary>{t("costsOptional")}</summary><p className="muted">{t("costsHelp")}</p>
      <div className="row"><Field label={t("currency")}><input name="currency" value={costs?.currency ?? ""} size={8} onChange={(e) => put({ currency: e.target.value })} /></Field>
        <Field label={t("priceYear")}><input inputMode="numeric" value={costs?.price_year ?? ""} size={6} onChange={(e) => put({ price_year: Number(e.target.value.replace(/\D/g, "")) })} /></Field></div>
      <Lines title={t("costItems")} items={costs?.items ?? []} add={t("addCost")} onChange={(items) => put({ items })}
        make={() => ({ id: nextId("c", costs?.items ?? []), label: { en: "" }, kind: "budget", by_year: {}, source: { text: "" } })}>
        {(item, change) => <><input aria-label={t("inWords")} placeholder={t("inWords")} value={said(item.label, lang)} onChange={(e) => change({ label: write(item.label, lang, e.target.value) })} />
          <select aria-label={t("costKind")} value={item.kind} onChange={(e) => change({ kind: e.target.value })}>{["budget", "compliance", "opportunity"].map((name) => <option key={name} value={name}>{tk("cost_", name)}</option>)}</select>
          <input aria-label={t("amountsByYear")} placeholder="2021: 180000; 2022: 120000" defaultValue={Object.entries(item.by_year).map(([y, a]) => `${y}: ${a}`).join("; ")} onBlur={(e) => change({ by_year: years(e.target.value) })} />
          <input aria-label={t("figureSource")} placeholder={t("figureSource")} value={item.source?.text ?? ""} onChange={(e) => change({ source: { text: e.target.value } })} /></>}</Lines>
      <div className="row"><Field label={t("discountRate")}><input inputMode="decimal" defaultValue={rate ? rate.value * 100 : ""} size={6} onBlur={(e) => value({ discount_rate: e.target.value === "" ? undefined : { value: Number(e.target.value.replace(",", ".")) / 100, source: rate?.source ?? { text: "" } } })} /></Field>
        {rate && <Field label={t("figureSource")}><input value={rate.source.text} onChange={(e) => value({ discount_rate: { ...rate, source: { text: e.target.value } } })} /></Field>}</div>
      {indicators.map((indicator) => {
        const now = worth.outcomes?.find((o) => o.outcome === indicator.id);
        const change = (patch: Partial<NonNullable<typeof now>>) => value({ outcomes: [...(worth.outcomes ?? []).filter((o) => o.outcome !== indicator.id), { outcome: indicator.id, unit: { en: "" }, ...now, ...patch }] });
        return (
          <div key={indicator.id} className="row"><strong>{indicator.id}</strong>
            <Field label={t("oneUnit", { name: pick(indicator.label) || indicator.variable })}><input value={said(now?.unit, lang)} onChange={(e) => change({ unit: write(now?.unit, lang, e.target.value) })} /></Field>
            <Field label={t("worthOfOne")}><input inputMode="decimal" size={8} defaultValue={now?.value?.amount.value ?? ""} onBlur={(e) => change({ value: e.target.value === "" ? undefined : { amount: { kind: "fixed", value: Number(e.target.value.replace(",", ".")) }, source: now?.value?.source ?? { text: "" } } })} /></Field>
            {now?.value && <Field label={t("figureSource")}><input value={now.value.source.text} onChange={(e) => now.value && change({ value: { ...now.value, source: { text: e.target.value } } })} /></Field>}</div>);
      })}
    </details>
  );
}

// ---- 5. the check --------------------------------------------------------------------

function CheckStep({ draft, onCreated }: { draft: number; onCreated: () => void }) {
  const { t, tk, pick } = useI18n();
  const [found, setFound] = useState<Awaited<ReturnType<typeof api.checkDraft>> | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const work = async (what: () => Promise<void>) => { setBusy(true); setError(""); try { await what(); } catch (caught) { setError((caught as Error).message); } setBusy(false); };
  return (
    <section className="card" data-testid="step-check">
      <h2>{t("step_check")}</h2><p className="muted">{t("checkHelp")}</p>
      <div className="actions"><button type="button" disabled={busy} className={found ? "" : "primary"} data-testid="check-draft" onClick={() => work(async () => { setFound(null); setFound(await api.checkDraft(draft)); })}>{t(busy ? "checking" : "checkOnData")}</button>
        {found && <button type="button" className="primary" disabled={busy} data-testid="create-study" onClick={() => work(async () => { await api.createFromDraft(draft); onCreated(); })}>{t("createStudy")}</button>}</div>
      {error && <p className="error" role="alert" data-testid="check-error">{error}</p>}
      {found && <div data-testid="check-result">
        <p><Badge tone="validated">{t("dataReady")}</Badge> {found.units > 0 && t("unitsRead", { n: found.units })}</p>
        <ul>{Object.entries(found.datasets).map(([name, item]) => <li key={name}>{name}: {Object.entries(item).filter(([k]) => k !== "shape").map(([k, v]) => `${v} ${tk("count_", k)}`).join(", ")}</li>)}</ul>
        {found.undeclared.length > 0 && <p className="muted">{t("undeclared")}{t("colon")}{found.undeclared.map((name) => tk("part_", name)).join(", ")}. {t("undeclaredHelp")}</p>}
        {found.questions === 0 && <p className="muted">{t("noQuestionYet")}</p>}
        <details><summary>{t("journal")}</summary><DataTable columns={["step", "source", "message", "counts"]} rows={found.journal.map((e) => ({ step: pick(e.step), source: e.source, message: pick(e.message), counts: pick(e.counted) }))} /></details></div>}
    </section>
  );
}

export function Builder({ draft }: { draft: number }) {
  const { t } = useI18n();
  const [loaded, reload] = useLoad(() => api.draft(draft), [draft]);
  const [vocabulary] = useLoad(api.vocabulary, []);
  const [step, setStep] = useState<Step>("policy");
  const [content, setContent] = useState<DraftContent | null>(null);
  const [error, setError] = useState("");
  const go = async (next: Step) => {
    setError("");
    try { if (content) await api.saveDraft(draft, content); setStep(next); } catch (caught) { setError((caught as Error).message); }
  };
  return (
    <Async value={loaded}>{(data) => (
      <Async value={vocabulary}>{(words) => {
        const now = content ?? data.content, steps = stepsOf(now), at = steps.indexOf(step);
        const common: Common = { content: now, set: setContent, vocabulary: words, draft, files: data.files, reload };
        const planning = { ...common, study: data.study, save: async (next: DraftContent) => { setContent(next); await api.saveDraft(draft, next); } };
        return (
          <div data-testid="builder" data-step={step}>
            <div className="page-head"><div><p className="eyebrow"><a href="#/">{t("studies")}</a> / {t("newStudy")}</p><h1>{data.title}</h1></div></div>
            <nav className="tabs" aria-label={t("newStudy")}>{steps.map((name, index) => (
              <button key={name} type="button" className="tab" aria-current={name === step ? "step" : undefined} data-testid={`go-${name}`} onClick={() => void go(name)}>{index + 1}. {t(`step_${name}`)}</button>))}</nav>
            {step === "policy" && <PolicyStep {...common} />}
            {step === "expected" && <ExpectedStep {...planning} />}
            {step === "designs" && <DesignsStep {...planning} />}
            {step === "protocol" && <ProtocolStep {...planning} />}
            {step === "files" && <FilesStep {...common} />}
            {step === "columns" && <ColumnsStep {...common} />}
            {step === "questions" && <QuestionsStep {...common} />}
            {step === "check" && <CheckStep draft={draft} onCreated={() => { window.location.hash = "#/"; }} />}
            {error && <p className="error" role="alert">{error}</p>}
            <div className="actions">{at > 0 && <button type="button" onClick={() => void go(steps[at - 1] ?? "policy")}>{t("back")}</button>}
              {at < steps.length - 1 && <button type="button" className="primary" data-testid="next-step" onClick={() => void go(steps[at + 1] ?? "check")}>{t("saveAndContinue")}</button>}</div>
          </div>);
      }}</Async>)}</Async>
  );
}
