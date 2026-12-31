// The pages of a study, in the order of the work, and the step that comes next.
import { useEffect, useState } from "react";
import { can, type Me, type Stage } from "./api";
import { useI18n } from "./i18n";
import { Badge } from "./ui";

export type Tab = "overview" | "quality" | "structure" | "atypical" | "dynamics" | "text" | "findings" | "insights"
  | "advisor" | "reports" | "compare" | "exchange" | "questions" | "policy" | "plan" | "library" | "voices" | "linkage";

const GROUPS: { name: "" | "prepare" | "results" | "conclude"; tabs: Tab[] }[] = [
  { name: "", tabs: ["overview"] },
  { name: "prepare", tabs: ["policy", "library", "voices", "quality", "linkage", "advisor", "plan"] },
  { name: "results", tabs: ["questions", "findings", "structure", "atypical", "dynamics", "text"] },
  { name: "conclude", tabs: ["insights", "exchange", "reports", "compare"] },
];

const WIDE = "(min-width: 900px)";
function useWide(): boolean {
  const [wide, setWide] = useState(() => window.matchMedia(WIDE).matches);
  useEffect(() => {
    const query = window.matchMedia(WIDE), follow = () => setWide(query.matches);
    query.addEventListener("change", follow);
    return () => query.removeEventListener("change", follow);
  }, []);
  return wide;
}

/** The step in words. Whoever cannot take it reads who can. */
export function NextStep({ stage, run, me }: { stage: Stage | null; run: number; me: Me }) {
  const { t, tk } = useI18n();
  if (!stage || stage.next === "") return null;
  const mine = stage.role === "" || can(me, stage.role);
  const words = t(`next_${stage.next}`, { n: stage.pending });
  return (
    <div className="next-step" data-testid="next-step" data-step={stage.next}>
      <span className="muted small">{t("nextStep")}</span>
      {mine && stage.next !== "wait" ? <a className="button primary" href={`#/runs/${run}/${stage.page}`}>{words}</a> : <strong>{words}</strong>}
      {!mine && stage.role !== "" && <span className="muted small">{t("nextBy", { who: tk("role_", stage.role).toLowerCase() })}</span>}
    </div>
  );
}

export function StudyMenu({ tabs, current, run, me, stage }: { tabs: Tab[]; current: Tab; run: number; me: Me; stage: Stage | null }) {
  const { t } = useI18n();
  const wide = useWide();
  const [open, setOpen] = useState(false);
  useEffect(() => setOpen(false), [current]);
  return (
    <aside className="side">
      <NextStep stage={stage} run={run} me={me} />
      <details className="menu" open={wide || open} onToggle={(e) => { if (!wide) setOpen(e.currentTarget.open); }}>
        <summary>{t("menuPages")} · <strong>{t(`tab_${current}`)}</strong></summary>
        <nav aria-label={t("menuPages")} data-testid="menu">
          {GROUPS.map((group) => ({ ...group, tabs: group.tabs.filter((name) => tabs.includes(name)) }))
            .filter((group) => group.tabs.length > 0).map((group) => (
              <div key={group.name} role="group" aria-label={group.name ? t(`group_${group.name}`) : undefined}>
                {group.name && <p className="group" aria-hidden="true">{t(`group_${group.name}`)}</p>}
                {group.tabs.map((name) => (
                  <a key={name} href={`#/runs/${run}/${name}`} aria-current={name === current ? "page" : undefined}
                     data-testid={`tab-${name}`}><span>{t(`tab_${name}`)}</span>
                    {name === "findings" && stage !== null && stage.pending > 0 &&
                      <Badge tone="candidate"><span aria-label={t("next_decide", { n: stage.pending })}>{stage.pending}</span></Badge>}</a>))}
              </div>))}
        </nav>
      </details>
    </aside>
  );
}

/** The path of a study, from the plan to the reports: what is done, what is under way, what is to come. */
export function Path({ stage, run }: { stage: Stage; run: number }) {
  const { t } = useI18n();
  const reviewed = stage.signed || (stage.pending === 0 && (stage.next === "sign_off"));
  const steps: { name: "plan" | "review" | "sign" | "reports"; page: Tab; done: boolean; here: boolean }[] = [
    { name: "plan", page: "plan", done: stage.plan === "locked", here: ["lock_plan", "wait", "repair_plan"].includes(stage.next) },
    { name: "review", page: "findings", done: reviewed, here: stage.next === "decide" },
    { name: "sign", page: "findings", done: stage.signed, here: stage.next === "sign_off" },
    { name: "reports", page: "reports", done: stage.signed, here: false },
  ];
  const shown = steps.filter((step) => step.name !== "plan" || stage.plan !== "none");
  return (
    <section className="card" data-testid="path">
      <h2>{t("pathTitle")}</h2>
      <ol className="path">{shown.map((step, index) => {
        const state = step.done ? "done" : step.here ? "here" : "later";
        return (
          <li key={step.name} data-step={step.name} data-state={state} aria-current={step.here ? "step" : undefined}>
            <span className="mark" aria-hidden="true">{step.done ? "✓" : index + 1}</span>
            <div><a href={`#/runs/${run}/${step.page}`}>{t(`path_${step.name}`)}</a>
              <span className="muted small">{t(step.name === "review" && step.here ? "next_decide" : `path_${state}`, { n: stage.pending })}</span></div>
          </li>);
      })}</ol>
      {stage.next !== "" && <p className="muted">{t(`why_${stage.next}`)}</p>}
    </section>
  );
}
