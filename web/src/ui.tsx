// Small shared pieces: data loading, tables, badges.
import { useContext, useEffect, useState, type ReactNode } from "react";
import { api, waitForJob, type Cell, type Job, type Row, type Table } from "./api";
import { useI18n, type I18n } from "./i18n";
import { Origins } from "./picture";

export type Loaded<T> = { state: "loading" } | { state: "error"; message: string } | { state: "ready"; data: T };

export function useLoad<T>(load: () => Promise<T>, deps: unknown[]): [Loaded<T>, () => void] {
  const [value, setValue] = useState<Loaded<T>>({ state: "loading" });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    load().then((data) => { if (live) setValue({ state: "ready", data }); })
      .catch((error: Error) => { if (live) setValue({ state: "error", message: error.message }); });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return [value, () => setTick((n) => n + 1)];
}

export function Async<T>({ value, children }: { value: Loaded<T>; children: (data: T) => ReactNode }) {
  const { t } = useI18n();
  if (value.state === "loading") return <p className="muted" aria-busy="true">{t("loading")}…</p>;
  if (value.state === "error") return <p className="error" role="alert">{t("errorPrefix")}{t("colon")}{value.message}</p>;
  return <>{children(value.data)}</>;
}

/** Work in progress on the model: how far it is, the time left at the pace seen so far, and a way to stop. */
export function JobProgress({ job }: { job: Job }) {
  const { t, tk } = useI18n();
  const [asked, setAsked] = useState(false);
  const [name = "", count = "", left = ""] = job.step.split(" ");
  const minutes = Math.ceil(Number(left) / 60);
  return (
    <div className="progress" role="status" data-testid="job-progress">
      <span className="spinner" aria-hidden="true" />
      <span>{asked || job.status === "stopping" ? t("stopping") : <>{tk("step_", name)}{count && ` ${count.replace("/", " / ")}`}
        {left && Number(left) > 0 && `, ${t("timeLeft", { n: minutes })}`}…</>}</span>
      {count && !asked && job.status === "running" && <button type="button" data-testid="stop-job" onClick={() => {
        setAsked(true);
        api.stopJob(job.id).catch(() => setAsked(false));
      }}>{t("stopJob")}</button>}
    </div>
  );
}

/** Start a job and follow it. Returns what to show while it runs, its error, and the starter. */
export function useJob(done: () => void): [Job | null, string, (start: () => Promise<{ job: number }>) => Promise<void>, (e: string) => void] {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState("");
  const run = async (start: () => Promise<{ job: number }>) => {
    setError("");
    try {
      const final = await waitForJob((await start()).job, setJob);
      if (final.status === "failed") setError(final.error);
    } catch (caught) { setError((caught as Error).message); }
    setJob(null);
    done();
  };
  return [job, error, run, setError];
}

export function Progress({ job, error }: { job: Job | null; error: string }) {
  return <>{job && <JobProgress job={job} />}{error && <p className="error" role="alert">{error}</p>}</>;
}

export function Badge({ tone, children }: { tone: string; children: ReactNode }) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}

export const humanise = (name: string): string => {
  const words = name.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
};

/** The name of a table of the engine. What follows a known name comes from the study pack. */
export const tableName = (name: string, tk: I18n["tk"]): string => {
  for (let end = name.length; end > 0; end = name.lastIndexOf("_", end - 1)) {
    const key = name.slice(0, end), found = tk("table_", key);
    if (found !== key.replace(/_/g, " ")) return end === name.length ? found : `${found} · ${name.slice(end + 1).replace(/_/g, " ")}`;
  }
  return humanise(name);
};
/** Columns whose cells hold a word of the engine, and not a value of the study. */
const WORDED = new Set(["group", "direction", "segment"]);
const WORDS = new Set<Cell>(["all", "matched", "unmatched", "atypical", "rest", "rising", "falling", "flat"]);

/** The cells the disclosure gate withheld in a row (the `withheld` column lists them). */
export const withheldIn = (row: Row): Set<string> =>
  new Set(String(row.withheld ?? "").split(";").map((name) => name.trim()).filter(Boolean));

export const numberOf = (row: Row, column: string): number | null => {
  const value = row[column];
  return typeof value === "number" && !withheldIn(row).has(column) ? value : null;
};

function CellView({ value, hidden }: { value: Cell; hidden: boolean }) {
  const { t, num } = useI18n();
  if (hidden) return <span className="withheld">{t("withheld")}</span>;
  if (value === null || value === "") return <span className="muted">–</span>;
  if (typeof value === "number") return <>{num(value, Math.abs(value) < 10 ? 3 : 1)}</>;
  if (typeof value === "boolean") return <>{t(value ? "yes" : "no")}</>;
  return <>{value}</>;
}

export function DataTable({ columns, rows, caption, limit = 12 }:
  { columns: string[]; rows: Row[]; caption?: string; limit?: number }) {
  const { t, tk } = useI18n();
  const [all, setAll] = useState(false);
  const shown = columns.filter((column) => column !== "withheld");
  const visible = all ? rows : rows.slice(0, limit);
  if (!rows.length) return <p className="muted">{t("noData")}</p>;
  return (
    <div className="table-wrap">
      <table>
        {caption && <caption>{caption}</caption>}
        <thead><tr>{shown.map((column) => <th key={column} scope="col" className={rows.every((row) => typeof row[column] === "number") ? "num" : undefined}>{tk("col_", column)}</th>)}</tr></thead>
        <tbody>
          {visible.map((row, index) => {
            const hidden = withheldIn(row);
            return (
              <tr key={index}>
                {shown.map((column) => (
                  <td key={column} className={typeof row[column] === "number" ? "num" : undefined}>
                    <CellView value={WORDED.has(column) && WORDS.has(row[column] ?? null) ? tk("word_", String(row[column])) : row[column] ?? null} hidden={hidden.has(column)} />
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
      {rows.length > limit && !all &&
        <button type="button" className="link" onClick={() => setAll(true)}>{t("showAll", { n: rows.length })}</button>}
    </div>
  );
}

export function TableCard({ table, open = false }: { table: Table; open?: boolean }) {
  const { t, tk, lang } = useI18n();
  const origin = useContext(Origins);
  return (
    <details className="card table-card" open={open}>
      <summary>
        <span>{tableName(table.name, tk)}</span>
        <span className="muted">{t("rows", { n: table.rows.length })}
          {table.withheld_cells > 0 && <> · {table.withheld_cells} {t("withheld")}</>}</span>
      </summary>
      <DataTable columns={table.columns} rows={table.rows} />
      {origin && <p className="take"><span>{t("takeTable")}</span>
        <a href={api.tableFile(origin.run, table.name, "xlsx", lang)} download data-testid="take-xlsx">Excel</a> <a href={api.tableFile(origin.run, table.name, "csv", lang)} download data-testid="take-csv">CSV</a></p>}
    </details>
  );
}
