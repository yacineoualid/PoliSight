// A rule as a list of terms: every variable, comparison and value is chosen, nothing is typed as code.
import { useI18n } from "./i18n";

export interface Term { var: string; op: string; value?: unknown }
export type RuleTree = Term | { all: RuleTree[] } | { any: RuleTree[] } | { not: RuleTree };
const OPERATORS = ["==", "!=", "<", "<=", ">", ">=", "between", "in", "is_missing"];

/** The terms of a rule this editor can show: one level of `all` or `any`. Null for a deeper rule. */
export function flat(rule: RuleTree | undefined): { how: "all" | "any"; terms: Term[] } | null {
  if (!rule) return { how: "all", terms: [] };
  if ("var" in rule) return { how: "all", terms: [rule] };
  const how = "all" in rule ? "all" : "any" in rule ? "any" : null;
  if (!how) return null;
  const parts = (rule as Record<string, RuleTree[]>)[how] ?? [];
  return parts.every((part) => "var" in part) ? { how, terms: parts as Term[] } : null;
}

const parse = (op: string, text: string): unknown => {
  const one = (part: string): unknown => (part.trim() !== "" && !Number.isNaN(Number(part)) ? Number(part) : part.trim());
  return op === "in" || op === "between" ? text.split(";").map(one) : one(text);
};
const shown = (value: unknown): string => (Array.isArray(value) ? value.join("; ") : value === undefined ? "" : String(value));

export function RuleEditor({ rule, variables, onChange, testid }:
  { rule: RuleTree | undefined; variables: string[]; onChange: (rule: RuleTree | undefined) => void; testid?: string }) {
  const { t, tk } = useI18n();
  const known = flat(rule);
  if (!known) return <p className="muted">{t("ruleTooDeep")}</p>;
  const { how, terms } = known;
  const put = (next: Term[], as = how) =>
    onChange(next.length === 0 ? undefined : next.length === 1 ? next[0] : as === "all" ? { all: next } : { any: next });
  const change = (index: number, patch: Partial<Term>) => put(terms.map((term, i) => {
    if (i !== index) return term;
    const next = { ...term, ...patch };
    if (next.op === "is_missing") delete next.value; else if (next.value === undefined) next.value = "";
    return next;
  }));
  return (
    <div className="rule" data-testid={testid}>
      {terms.length > 1 && (
        <label className="inline">{t("ruleHow")}
          <select value={how} onChange={(e) => put(terms, e.target.value as "all" | "any")}>
            <option value="all">{t("ruleAll")}</option><option value="any">{t("ruleAny")}</option></select></label>)}
      {terms.map((term, index) => (
        <div key={index} className="row">
          <select aria-label={t("variable")} value={term.var} onChange={(e) => change(index, { var: e.target.value })}>
            {variables.map((name) => <option key={name}>{name}</option>)}</select>
          <select aria-label={t("comparison")} value={term.op} onChange={(e) => change(index, { op: e.target.value })}>
            {OPERATORS.map((op) => <option key={op} value={op}>{tk("op_", op)}</option>)}</select>
          {term.op !== "is_missing" && <input aria-label={t("value")} defaultValue={shown(term.value)} placeholder={term.op === "in" || term.op === "between" ? "a; b" : ""}
            onBlur={(e) => change(index, { value: parse(term.op, e.target.value) })} />}
          <button type="button" onClick={() => put(terms.filter((_, i) => i !== index))}>{t("remove")}</button>
        </div>))}
      <button type="button" disabled={variables.length === 0} onClick={() => put([...terms, { var: variables[0] ?? "", op: "==", value: "" }])}>{t("addTerm")}</button>
    </div>
  );
}
