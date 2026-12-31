// The theory of change with its evidence: what an accepted result says of a link is placed by an analyst and decided on by
// a reviewer. The state of a link is a word of a closed list. Nothing here measures an effect.
import { useState } from "react";
import { api, can, type LinkState, type Localised, type Me, type PlacedEvidence, type TheoryState } from "./api";
import { SIGN, TheoryChart } from "./charts";
import { useI18n } from "./i18n";
import { Async, Badge, useLoad } from "./ui";

const TONE: Record<string, string> = { supported: "validated", contradicted: "rejected", mixed: "candidate", unsettled: "neutral", unexamined: "neutral" };
const WAITS: Record<string, string> = { waiting: "candidate", rejected: "rejected", fallen: "rejected" };

interface Tools { run: number; me: Me; data: TheoryState; act: (work: () => Promise<unknown>) => Promise<void> }

function Placed({ item, run, me, act }: Tools & { item: PlacedEvidence }) {
  const { t, tk, lang, pick } = useI18n();
  const said = item.why[lang] ?? item.why.en ?? item.why.fr ?? "";
  return (
    <div className="placed" data-testid="evidence" data-id={item.id} data-state={item.state}>
      <p><strong>{tk("says_", item.says)}</strong>{t("colon")}{said} <span className="muted">{pick(item.mention)}</span></p>
      <p className="muted small">{item.id} · {item.by}{item.reviewer && ` · ${tk("evidence_", item.state)} ${t("byWhom", { who: item.reviewer })}`}{item.certainty.en && ` · ${t("byItself")} ${pick(item.certainty as Localised).toLowerCase()}`}
        {item.state !== "accepted" && <> <Badge tone={WAITS[item.state] ?? "neutral"}>{tk("evidence_", item.state)}</Badge></>}</p>
      {item.comment && <p className="muted small">{item.comment}</p>}
      <div className="actions">
        {can(me, "reviewer") && item.state === "waiting" && <><button type="button" data-testid="accept-evidence" onClick={() => void act(() => api.actOnEvidence(run, item.id, "accept"))}>{t("accept")}</button>
          <button type="button" onClick={() => void act(() => api.actOnEvidence(run, item.id, "reject"))}>{t("reject")}</button></>}
        {can(me, "analyst") && ["waiting", "accepted"].includes(item.state) && <button type="button" className="link" data-testid="withdraw-evidence" onClick={() => void act(() => api.actOnEvidence(run, item.id, "withdraw"))}>{t("withdraw")}</button>}
      </div>
    </div>
  );
}

function Place({ target, factor, run, data, act }: Tools & { target: string; factor: boolean }) {
  const { t, tk, lang, pick } = useI18n();
  const [open, setOpen] = useState(false);
  const [finding, setFinding] = useState(""), [says, setSays] = useState(""), [why, setWhy] = useState("");
  if (!open) return <button type="button" data-testid="place" onClick={() => setOpen(true)}>{t("placeEvidence")}</button>;
  // An effect is that of the whole policy: on most links, it cannot settle anything.
  const picked = data.findings.find((f) => f.id === finding);
  const only = picked?.detected === false || (!factor && picked?.settles && !picked.settles.includes(target)) ? "unsettled" : "";
  const chosen = only || says;
  return (
    <form className="form" data-testid="place-form" onSubmit={(event) => {
      event.preventDefault();
      void act(async () => { await api.placeEvidence(run, { target, finding, says: chosen, why: { [lang]: why } }); setOpen(false); setFinding(""); setSays(""); setWhy(""); });
    }}>
      <label>{t("acceptedResult")}<select name="finding" required value={finding} onChange={(e) => setFinding(e.target.value)}><option value="">{t("choose")}</option>
        {data.findings.map((f) => <option key={f.id} value={f.id}>{f.id}. {pick(f.statement).slice(0, 140)}</option>)}</select></label>
      <label>{t(factor ? "saysOfFactor" : "saysOfLink")}<select name="says" required value={chosen} disabled={only !== ""} onChange={(e) => setSays(e.target.value)}><option value="">{t("choose")}</option>
        {data.says.map((name) => <option key={name} value={name}>{tk(factor ? "says_factor_" : "says_", name)}</option>)}</select>{only && <small data-testid="only-unsettled">{t(picked?.detected === false ? "onlyUnsettled" : "onlyWholePolicy")}</small>}</label>
      <label>{t("whySo")}<textarea name="why" rows={2} required maxLength={600} value={why} onChange={(e) => setWhy(e.target.value)} /><small>{t("whySoHelp")}</small></label>
      <div className="actions"><button type="submit" className="primary">{t("placeIt")}</button><button type="button" onClick={() => setOpen(false)}>{t("cancel")}</button></div>
    </form>
  );
}

function On({ target, factor = false, ...tools }: Tools & { target: string; factor?: boolean }) {
  const { t } = useI18n();
  const { data, me } = tools, mine = data.evidence.filter((e) => e.target === target);
  const live = mine.filter((e) => ["accepted", "waiting"].includes(e.state)), past = mine.filter((e) => !live.includes(e));
  return (
    <>{live.map((item) => <Placed key={item.id} item={item} {...tools} />)}
      {past.length > 0 && <details><summary>{t("noLongerStands", { n: past.length })}</summary>{past.map((item) => <Placed key={item.id} item={item} {...tools} />)}</details>}
      {can(me, "analyst") && (data.findings.length > 0 ? <Place target={target} factor={factor} {...tools} /> : mine.length === 0 && <span className="muted">{t("nothingToPlace")}</span>)}
      {!can(me, "analyst") && mine.length === 0 && <span className="muted">–</span>}</>
  );
}

const Sample = ({ state }: { state: LinkState }) => (
  <svg viewBox="0 0 48 20" width="48" height="20" aria-hidden="true"><path d="M2,10 L46,10" className={`sample link-${state}`} />
    {SIGN[state] && <><circle cx="24" cy="10" r="8" className={`sign sign-${state}`} /><text x="24" y="15" textAnchor="middle" className={`sign-text sign-${state}`}>{SIGN[state]}</text></>}</svg>);

export function TheoryCard({ run, me }: { run: number; me: Me }) {
  const { t, tk, pick } = useI18n();
  const [value, reload] = useLoad(() => api.theory(run), [run]);
  const [error, setError] = useState("");
  const act = async (work: () => Promise<unknown>) => { setError(""); try { await work(); reload(); } catch (caught) { setError((caught as Error).message); } };
  return (
    <Async value={value}>{(data) => {
      const { theory } = data, said = Object.fromEntries(theory.nodes.map((node) => [node.id, pick(node.text)]));
      const id = (link: { source: string; target: string }) => `${link.source}>${link.target}`, rank = (state?: LinkState) => (state ? data.states.indexOf(state) : 0);
      const links = [...theory.links].sort((a, b) => rank(data.links[id(a)]) - rank(data.links[id(b)]));
      const present = data.states.filter((state) => Object.values(data.links).includes(state)), tools = { run, me, data, act };
      return (
        <section className="card" data-testid="theory">
          <TheoryChart title={t("theoryOfChange")} subtitle={t("theoryNote")} theory={theory} states={data.links}
            legend={<ul className="signs" data-testid="signs">{present.map((state) => <li key={state}><Sample state={state} /> {tk("link_", state)}</li>)}</ul>} />
          <p className="note">{t("notAnEffect")}</p>
          {error && <p className="error" role="alert" data-testid="theory-error">{error}</p>}
          <h3>{t("linksAndEvidence")}</h3>
          <div className="table-wrap"><table className="evidence">
            <thead><tr><th>{t("fromNode")}</th><th>{t("leadsTo")}</th><th>{t("assumption")}</th><th>{t("stateOfLink")}</th><th>{t("evidence")}</th></tr></thead>
            <tbody>{links.map((link) => { const state = data.links[id(link)] ?? "unexamined"; return (
              <tr key={id(link)} data-testid="theory-link" data-link={id(link)} data-state={state}><td>{link.source}. {said[link.source]}</td><td>{link.target}. {said[link.target]}</td>
                <td>{pick(link.assumption) || <span className="muted">–</span>}</td><td><Badge tone={TONE[state] ?? "neutral"}>{tk("link_", state)}</Badge></td><td><On target={id(link)} {...tools} /></td></tr>); })}</tbody></table></div>
          <h3>{t("stepsKnown")}</h3>
          <div className="table-wrap"><table><thead><tr><th>{t("stepOf")}</th><th>{t("whatIsKnown")}</th><th>{t("findings")}</th></tr></thead>
            <tbody>{theory.nodes.map((node) => { const step = data.steps[node.id]; return (
              <tr key={node.id} data-testid="theory-step" data-state={step?.state}><td>{node.id}. {said[node.id]}</td><td>{tk("known_", step?.state ?? "unmeasured")}</td>
                <td>{step && step.findings.length > 0 ? <a href={`#/runs/${run}/findings`}>{step.findings.join(", ")}</a> : <span className="muted">–</span>}</td></tr>); })}</tbody></table></div>
          {theory.external_factors.length > 0 && <><h3>{t("externalFactors")}</h3><div className="table-wrap"><table className="evidence"><thead><tr><th>{t("factorOutside")}</th><th>{t("stateOfLink")}</th><th>{t("evidence")}</th></tr></thead>
            <tbody>{theory.external_factors.map((factor) => { const state = data.factors[factor.id] ?? "unexamined"; return (
              <tr key={factor.id} data-testid="theory-factor" data-state={state}><td>{pick(factor.text)}</td><td>{tk("factor_", state)}</td><td><On target={factor.id} factor {...tools} /></td></tr>); })}</tbody></table></div></>}
          {data.alone.length > 0 && <p className="note" data-testid="placed-alone">{t("placedAlone", { ids: data.alone.join(", ") })}</p>}
        </section>);
    }}</Async>
  );
}
