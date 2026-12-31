// The analysis plan on screen: what is asked, by which design, on which data. It is checked, then locked.
import { useEffect, useState } from "react";
import { api, type PlanEntry, type PlanMethod, type PlanOptions } from "./api";
import { useI18n } from "./i18n";
import { RuleEditor, type RuleTree } from "./rules";
import { Async, Badge, useLoad } from "./ui";

type Schema = { type?: string; items?: { type?: string }; prefixItems?: { type?: string }[]; anyOf?: Schema[]; default?: unknown; enum?: string[] };
interface Figure { kind: "fixed" | "triangular"; value?: number; low?: number; high?: number }
interface FromWhere { source?: string; rate?: Figure; method?: string; assumed?: Figure; origin?: string }
interface Alternative { id: string; label: { en: string }; rule?: RuleTree; amount?: { kind: "fixed"; value: number } }

const variablesOf = (options: PlanOptions, dataset: string, roles?: string[]): string[] =>
  Object.entries(options.datasets[dataset]?.roles ?? {}).filter(([role]) => !roles || roles.includes(role))
    .flatMap(([, value]) => value);

function Several({ label, all, chosen, onChange, said }:
  { label: string; all: string[]; chosen: string[]; onChange: (next: string[]) => void; said?: (name: string) => string }) {
  if (all.length === 0) return null;
  return (
    <fieldset><legend>{label}</legend><div className="checks">{all.map((name) => (
      <label key={name}><input type="checkbox" checked={chosen.includes(name)}
        onChange={() => onChange(chosen.includes(name) ? chosen.filter((x) => x !== name) : [...chosen, name])} />{said?.(name) || name}</label>))}</div></fieldset>
  );
}

/** Alternatives to the rule in force: who would enter and leave, and at what cost. */
function Alternatives({ value, variables, onChange }: { value: Alternative[]; variables: string[]; onChange: (next: Alternative[]) => void }) {
  const { t } = useI18n();
  const change = (index: number, patch: Partial<Alternative>) => onChange(value.map((a, i) => (i === index ? { ...a, ...patch } : a)));
  return (
    <fieldset data-testid="alternatives"><legend>{t("alternatives")}</legend>
      {value.map((option, index) => (
        <div key={index} className="card nested">
          <label>{t("ruleName")}<input value={option.label.en} maxLength={80}
            onChange={(e) => change(index, { label: { ...option.label, en: e.target.value } })} /></label>
          <RuleEditor rule={option.rule} variables={variables} onChange={(rule) => change(index, { rule })} />
          <label>{t("fixedAmount")}<input inputMode="decimal" defaultValue={option.amount?.value ?? ""}
            onBlur={(e) => change(index, { amount: e.target.value === "" ? undefined : { kind: "fixed", value: Number(e.target.value) } })} /></label>
          <button type="button" onClick={() => onChange(value.filter((_, i) => i !== index))}>{t("remove")}</button>
        </div>))}
      <button type="button" onClick={() => onChange([...value, { id: `rule_${value.length + 1}`, label: { en: "" } }])} data-testid="add-alternative">{t("addAlternative")}</button>
    </fieldset>
  );
}

/** A figure that nobody measured: a value, a range when one is known, and where it comes from. */
function Assumed({ figure, origin, onChange }: { figure: Figure | undefined; origin: string; onChange: (figure: Figure, origin: string) => void }) {
  const { t } = useI18n();
  const now: Figure = figure ?? { kind: "fixed" };
  const put = (name: "value" | "low" | "high", text: string) => {
    const next: Figure = { ...now, [name]: text === "" ? undefined : Number(text.replace(",", ".")) };
    onChange({ ...next, kind: next.low !== undefined && next.high !== undefined ? "triangular" : "fixed" }, origin);
  };
  return (
    <div className="row">
      {(["value", "low", "high"] as const).map((name) => <label key={name}>{t(name === "value" ? "centralValue" : name === "low" ? "lowest" : "highest")}
        <input inputMode="decimal" size={7} defaultValue={now[name] ?? ""} onBlur={(e) => put(name, e.target.value)} /></label>)}
      <label>{t("figureSource")}<input defaultValue={origin} onBlur={(e) => onChange(now, e.target.value)} /></label>
    </div>
  );
}

function TakeUp({ value, onChange }: { value: FromWhere; onChange: (next: FromWhere) => void }) {
  const { t, tk } = useI18n();
  const source = value.source ?? "observed";
  return <>
    <label>{t("param_take_up")}<select value={source} onChange={(e) => onChange({ source: e.target.value })}>
      {["observed", "assumed", "full"].map((name) => <option key={name} value={name}>{tk("take_up_", name)}</option>)}</select></label>
    {source === "assumed" && <Assumed figure={value.rate} origin={value.origin ?? ""} onChange={(rate, origin) => onChange({ source, rate, origin })} />}</>;
}

/** Where a cost analysis takes its effect: an accepted finding of a design, or a figure that somebody assumes. */
function EffectFrom({ value, designs, onChange }: { value: FromWhere; designs: PlanMethod[]; onChange: (next: FromWhere) => void }) {
  const { t, pick } = useI18n();
  const assumed = value.assumed !== undefined;
  return <>
    <label>{t("param_effect")}<select value={assumed ? "*" : value.method ?? ""} onChange={(e) => onChange(e.target.value === "*" ? { assumed: { kind: "fixed" }, origin: "" } : { method: e.target.value })}>
      <option value="">{t("choose")}</option>{designs.map((m) => <option key={m.id} value={m.id}>{pick(m.title)}</option>)}<option value="*">{t("assumedEffect")}</option></select></label>
    {assumed && <Assumed figure={value.assumed} origin={value.origin ?? ""} onChange={(figure, origin) => onChange({ assumed: figure, origin })} />}</>;
}

/** Parameters of a method, from what it declares: numbers, choices, and variables of the dataset. */
function Parameters({ method, entry, options, onChange }:
  { method: PlanMethod; entry: PlanEntry; options: PlanOptions; onChange: (parameters: Record<string, unknown>) => void }) {
  const { t, tk } = useI18n();
  const fields = Object.entries((method.parameters.properties ?? {}) as Record<string, Schema>);
  const parameters = entry.parameters ?? {};
  const set = (name: string, value: unknown) => {
    const next = { ...parameters, [name]: value };
    if (value === undefined || value === "" || (Array.isArray(value) && value.length === 0)) delete next[name];
    onChange(next);
  };
  return <>{fields.map(([name, declared]) => {
    const label = tk("param_", name);
    const schema = declared.anyOf?.find((option) => option.type !== "null" && (option.type !== undefined || option.enum)) ?? declared;
    if (name === "covariates") return <Several key={name} label={label} chosen={(parameters[name] as string[]) ?? []} onChange={(v) => set(name, v)}
      all={variablesOf(options, entry.dataset, ["covariate", "equity_dimension", "entry_period"])} />;
    if (name === "alternatives") return <Alternatives key={name} value={(parameters[name] as Alternative[]) ?? []} onChange={(v) => set(name, v)}
      variables={variablesOf(options, entry.dataset, ["covariate", "running_variable", "equity_dimension", "entry_period"])} />;
    if (name === "take_up") return <TakeUp key={name} value={(parameters[name] as FromWhere) ?? {}} onChange={(v) => set(name, v)} />;
    if (name === "effect") return <EffectFrom key={name} value={(parameters[name] as FromWhere) ?? {}} onChange={(v) => set(name, v)}
      designs={options.methods.filter((m) => m.family === "impact")} />;
    if (name === "exact") return <Several key={name} label={label} chosen={(parameters[name] as string[]) ?? []} onChange={(v) => set(name, v)}
      all={variablesOf(options, entry.dataset, ["covariate", "equity_dimension"])} />;
    if (schema.type === "array") {
      const numbers = (schema.items ?? schema.prefixItems?.[0])?.type !== "string";
      const now = (parameters[name] ?? declared.default ?? []) as unknown[];
      return <label key={name}>{label}<input defaultValue={now.join("; ")} placeholder="a; b"
        onBlur={(e) => set(name, e.target.value.split(";").map((x) => x.trim()).filter(Boolean).map((x) => (numbers ? Number(x.replace(",", ".")) : x)))} /></label>;
    }
    if (schema.type === "integer" || schema.type === "number") return (
      <label key={name}>{label}<input inputMode="decimal" defaultValue={String(parameters[name] ?? declared.default ?? "")}
        onBlur={(e) => set(name, e.target.value === "" ? undefined : Number(e.target.value))} /></label>);
    if (schema.type === "boolean") return (
      <label key={name} className="inline"><input type="checkbox" checked={Boolean(parameters[name] ?? declared.default)}
        onChange={(e) => set(name, e.target.checked)} />{label}</label>);
    if (schema.enum) return (
      <label key={name}>{label}<select value={String(parameters[name] ?? declared.default ?? "")} onChange={(e) => set(name, e.target.value)}>
        {schema.enum.map((option) => <option key={option} value={option}>{tk("option_", option)}</option>)}</select></label>);
    return parameters[name] === undefined ? null
      : <p key={name} className="muted">{label}: <code>{JSON.stringify(parameters[name])}</code> <small>{t("keptAsDeclared")}</small></p>;
  })}</>;
}

function Entry({ entry, options, onChange, onRemove }:
  { entry: PlanEntry; options: PlanOptions; onChange: (entry: PlanEntry) => void; onRemove: () => void }) {
  const { t, tk, pick } = useI18n();
  const question = options.questions.find((q) => q.id === entry.question);
  const possible = options.methods.filter((m) => question && m.answers.includes(question.type));
  const method = options.methods.find((m) => m.id === entry.method);
  const outcomes = options.indicators.filter((i) => i.dataset === entry.dataset);
  const patch = (next: Partial<PlanEntry>) => onChange({ ...entry, ...next });
  const choose = (id: string) => {
    const next = options.methods.find((m) => m.id === id);
    const home = options.indicators.find((i) => i.id === question?.primary)?.dataset;
    patch({ method: id, dataset: next?.datasets.find((d) => d === home) ?? next?.datasets[0] ?? "", parameters: {} });
  };
  return (
    <article className="card nested" data-testid="plan-entry" data-method={entry.method}>
      <label>{t("evaluationQuestion")}
        <select name="question" value={entry.question} onChange={(e) => {
          const q = options.questions.find((x) => x.id === e.target.value);
          patch({ question: e.target.value, primary_outcome: q?.primary ?? null, secondary_outcomes: q?.secondary ?? [], method: "", dataset: "", parameters: {} });
        }}>{options.questions.map((q) => <option key={q.id} value={q.id}>{q.id}. {pick(q.text)}</option>)}</select></label>
      <label>{t("designUsed")}
        <select name="method" value={entry.method} onChange={(e) => choose(e.target.value)}>
          <option value="">{t("choose")}</option>
          {possible.map((m) => <option key={m.id} value={m.id} disabled={m.verdict === "N"}>{pick(m.title)}{m.verdict ? ` (${t(`advisor_${m.verdict}`)})` : ""}</option>)}</select></label>
      {method && <>
        {method.verdict && <p className="muted"><Badge tone={method.verdict === "F" ? "validated" : method.verdict === "C" ? "candidate" : "rejected"}>{t(`advisor_${method.verdict}`)}</Badge> {pick(method.reason)}</p>}
        {method.datasets.length > 1 && <label>{t("dataUsed")}
          <select value={entry.dataset} onChange={(e) => patch({ dataset: e.target.value })}>{method.datasets.map((d) => <option key={d}>{d}</option>)}</select></label>}
        <label>{t("primaryOutcome")}
          <select value={entry.primary_outcome ?? ""} onChange={(e) => patch({ primary_outcome: e.target.value || null })}>
            <option value="">{t("noneChosen")}</option>{outcomes.map((o) => <option key={o.id} value={o.id}>{pick(o.label)}</option>)}</select></label>
        <Several label={t("secondaryOutcomes")} said={(id) => pick(outcomes.find((o) => o.id === id)?.label)} all={outcomes.map((o) => o.id).filter((id) => id !== entry.primary_outcome)}
          chosen={entry.secondary_outcomes ?? []} onChange={(secondary_outcomes) => patch({ secondary_outcomes })} />
        {method.family === "impact" && <Several label={t("subgroups")} all={options.datasets[entry.dataset]?.groups ?? []}
          chosen={entry.subgroups ?? []} onChange={(subgroups) => patch({ subgroups })} />}
        <details><summary>{t("parameters")}</summary><div className="form">
          <Parameters method={method} entry={entry} options={options} onChange={(parameters) => patch({ parameters })} />
          <label>{t("alpha")}<input inputMode="decimal" defaultValue={String(entry.alpha ?? 0.05)} onBlur={(e) => patch({ alpha: Number(e.target.value) })} /></label>
          <label>{t("multiplicity")}<select value={entry.multiplicity ?? "holm"} onChange={(e) => patch({ multiplicity: e.target.value })}>
            {["holm", "bh", "none"].map((name) => <option key={name} value={name}>{tk("multiplicity_", name)}</option>)}</select></label>
        </div></details>
      </>}
      <button type="button" className="aside" onClick={onRemove}>{t("removeAnalysis")}</button>
    </article>
  );
}

export function PlanEditor({ run, proposed, busy, onLock }:
  { run: number; proposed: PlanEntry[]; busy: boolean; onLock: (body: { entries: PlanEntry[]; amends: number | null; reason: string }) => void }) {
  const { t, day } = useI18n();
  const [options] = useLoad(() => api.planOptions(run), [run]);
  const [entries, setEntries] = useState<PlanEntry[]>(proposed);
  const [amends, setAmends] = useState<number | null>(null);
  const [reason, setReason] = useState("");
  const [said, setSaid] = useState<{ ok: boolean; problem?: string } | null>(null);
  useEffect(() => setSaid(null), [entries, amends, reason]);
  const body = { entries, amends, reason };
  return (
    <Async value={options}>{(data) => (
      <div data-testid="plan-editor">
        {entries.map((entry, index) => (
          <Entry key={index} entry={entry} options={data} onChange={(next) => setEntries(entries.map((e, i) => (i === index ? next : e)))}
            onRemove={() => setEntries(entries.filter((_, i) => i !== index))} />))}
        <div className="actions">
          <button type="button" data-testid="add-analysis" disabled={data.questions.length === 0} onClick={() => {
            const first = data.questions[0];
            if (first) setEntries([...entries, { question: first.id, method: "", dataset: "", primary_outcome: first.primary, secondary_outcomes: first.secondary, parameters: {} }]);
          }}>{t("addAnalysis")}</button></div>
        {data.earlier.length > 0 && <div className="form">
          <label>{t("amendsPlan")}<select value={amends ?? ""} onChange={(e) => setAmends(e.target.value ? Number(e.target.value) : null)}>
            <option value="">{t("noneChosen")}</option>
            {data.earlier.map((lock) => <option key={lock.run} value={lock.run}>{t("run")} {lock.run}, {day(lock.at)}, {lock.hash.slice(0, 12)}</option>)}</select></label>
          {amends !== null && <label>{t("amendReason")}<input value={reason} maxLength={2000} onChange={(e) => setReason(e.target.value)} /></label>}
        </div>}
        {said && <p className={said.ok ? "note" : "error"} role="status" data-testid="plan-said">{said.ok ? t("planHolds") : said.problem}</p>}
        <div className="actions stay">
          <button type="button" data-testid="check-plan" onClick={async () => setSaid(await api.checkPlan(run, body))}>{t("checkPlan")}</button>
          <button type="button" className="primary" disabled={busy || entries.length === 0} data-testid="lock-plan" onClick={() => onLock(body)}>
            {t(busy ? "planRunning" : "planLock")}</button>
        </div>
      </div>)}</Async>
  );
}
