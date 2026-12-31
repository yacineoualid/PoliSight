// Charts drawn as SVG by the application itself: no chart library, no remote asset.
// Every chart sits next to its table (see DataTable), so no value is carried by colour alone.
import { useState, type ReactNode } from "react";
import type { Theory } from "./api";
import { useI18n } from "./i18n";

export const SERIES = ["var(--series-1)", "var(--series-2)", "var(--series-3)", "var(--series-4)",
  "var(--series-5)", "var(--series-6)", "var(--series-7)", "var(--series-8)"];

interface Tip { x: number; y: number; text: string }

function Frame({ title, subtitle, legend, children }:
  { title: string; subtitle: string; legend?: ReactNode; children: ReactNode }) {
  return (
    <figure className="chart">
      <figcaption><strong>{title}</strong><span>{subtitle}</span></figcaption>
      {legend}
      {children}
    </figure>
  );
}

function Tooltip({ tip }: { tip: Tip | null }) {
  if (!tip) return null;
  return <div className="tooltip" role="status" style={{ insetInlineStart: tip.x, insetBlockStart: tip.y }}>{tip.text}</div>;
}

function useTip(): [Tip | null, (event: React.MouseEvent, text: string) => void, () => void] {
  const [tip, setTip] = useState<Tip | null>(null);
  const show = (event: React.MouseEvent, text: string) => {
    const box = (event.currentTarget as Element).closest(".plot")?.getBoundingClientRect();
    if (box) setTip({ x: event.clientX - box.left + 12, y: event.clientY - box.top + 12, text });
  };
  return [tip, show, () => setTip(null)];
}

export interface Bar { label: string; value: number | null; hollow?: boolean; note?: string;
  /** Shown in place of the value, when the value would mislead (a window still open). */
  text?: string }

/** Horizontal bars, one series: magnitude by category, value at the tip. */
export function BarChart({ title, subtitle, bars, unit = "", max, digits = 1 }:
  { title: string; subtitle: string; bars: Bar[]; unit?: string; max?: number; digits?: number }) {
  const { num, t } = useI18n();
  const [tip, show, hide] = useTip();
  const top = max ?? Math.max(1, ...bars.map((b) => b.value ?? 0)) * 1.12;
  const rowHeight = 30, labelWidth = 92, width = 640, plotWidth = width - labelWidth - 70;
  return (
    <Frame title={title} subtitle={subtitle}>
      <div className="plot">
        <svg viewBox={`0 0 ${width} ${bars.length * rowHeight + 8}`} role="img" aria-label={title}>
          <line x1={labelWidth} x2={labelWidth} y1={0} y2={bars.length * rowHeight + 4} className="axis" />
          {bars.map((bar, index) => {
            const y = index * rowHeight + 7, length = bar.value === null ? 0 : (bar.value / top) * plotWidth;
            const text = bar.text ?? (bar.value === null ? t("withheld") : `${num(bar.value, digits)}${unit}`);
            return (
              <g key={bar.label} onMouseMove={(e) => show(e, `${bar.label}: ${text}${bar.note ? ` · ${bar.note}` : ""}`)}
                 onMouseLeave={hide}>
                <rect x={0} y={y - 7} width={width} height={rowHeight} fill="transparent" />
                <text x={labelWidth - 8} y={y + 12} textAnchor="end" className="tick">{bar.label}</text>
                {bar.value !== null && length > 0 && (
                  <path d={`M${labelWidth},${y} h${Math.max(0, length - 4)} a4,4 0 0 1 4,4 v10 a4,4 0 0 1 -4,4 h${-Math.max(0, length - 4)} z`}
                        fill={bar.hollow ? "var(--surface)" : SERIES[0]} stroke={SERIES[0]}
                        strokeWidth={bar.hollow ? 1.5 : 0} />
                )}
                <text x={labelWidth + length + 6} y={y + 13} className="value">{text}</text>
              </g>
            );
          })}
        </svg>
        <Tooltip tip={tip} />
      </div>
    </Frame>
  );
}

export interface Point { x: number; y: number | null }

/** One line over an ordered numeric axis. */
export function LineChart({ title, subtitle, points, xLabel }:
  { title: string; subtitle: string; points: Point[]; xLabel: string }) {
  const { num } = useI18n();
  const [tip, show, hide] = useTip();
  const known = points.filter((p): p is { x: number; y: number } => p.y !== null);
  if (known.length < 2) return null;
  const width = 640, height = 220, left = 44, right = 20, topPad = 14, bottom = 34;
  const xs = known.map((p) => p.x), ys = known.map((p) => p.y);
  const yMax = Math.max(...ys) * 1.1, yMin = Math.min(0, ...ys);
  const px = (x: number) => left + ((x - Math.min(...xs)) / (Math.max(...xs) - Math.min(...xs) || 1)) * (width - left - right);
  const py = (y: number) => topPad + (1 - (y - yMin) / (yMax - yMin || 1)) * (height - topPad - bottom);
  const ticks = [0, 1, 2, 3].map((i) => yMin + ((yMax - yMin) * i) / 3);
  return (
    <Frame title={title} subtitle={subtitle}>
      <div className="plot">
        <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={title}>
          {ticks.map((tick) => (
            <g key={tick}>
              <line x1={left} x2={width - right} y1={py(tick)} y2={py(tick)} className="grid" />
              <text x={left - 6} y={py(tick) + 4} textAnchor="end" className="tick">{num(tick, 2)}</text>
            </g>
          ))}
          <polyline points={known.map((p) => `${px(p.x)},${py(p.y)}`).join(" ")} fill="none"
                    stroke={SERIES[0]} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
          {known.map((p) => (
            <g key={p.x} onMouseMove={(e) => show(e, `${xLabel} ${p.x}: ${num(p.y, 3)}`)} onMouseLeave={hide}>
              <circle cx={px(p.x)} cy={py(p.y)} r={12} fill="transparent" />
              <circle cx={px(p.x)} cy={py(p.y)} r={4.5} fill={SERIES[0]} stroke="var(--surface)" strokeWidth={2} />
              <text x={px(p.x)} y={height - 14} textAnchor="middle" className="tick">{p.x}</text>
            </g>
          ))}
          <text x={(left + width - right) / 2} y={height - 1} textAnchor="middle" className="tick">{xLabel}</text>
        </svg>
        <Tooltip tip={tip} />
      </div>
    </Frame>
  );
}

export interface Stack { label: string; parts: { key: string; value: number | null }[] }

/** Horizontal bars stacked to 100 %: composition of each row. Colour follows the part's
    key in a fixed order, so a part keeps its colour in every chart of the run. */
export function StackedBars({ title, subtitle, stacks, keys, keyLabel }:
  { title: string; subtitle: string; stacks: Stack[]; keys: string[]; keyLabel: (key: string) => string }) {
  const { num, t } = useI18n();
  const [tip, show, hide] = useTip();
  const shown = keys.slice(0, SERIES.length);
  const rowHeight = 30, labelWidth = 92, width = 640, plotWidth = width - labelWidth - 12;
  return (
    <Frame title={title} subtitle={subtitle} legend={
      <ul className="legend">
        {shown.map((key, i) => <li key={key}><span className="swatch" style={{ background: SERIES[i] }} />{keyLabel(key)}</li>)}
      </ul>}>
      <div className="plot">
        <svg viewBox={`0 0 ${width} ${stacks.length * rowHeight + 8}`} role="img" aria-label={title}>
          {stacks.map((stack, row) => {
            const y = row * rowHeight + 7;
            let x = labelWidth;
            return (
              <g key={stack.label}>
                <text x={labelWidth - 8} y={y + 12} textAnchor="end" className="tick">{stack.label}</text>
                {shown.map((key, i) => {
                  const part = stack.parts.find((p) => p.key === key);
                  if (!part || part.value === null) return null;
                  const w = (part.value / 100) * plotWidth, x0 = x;
                  x += w;
                  const label = `${stack.label} · ${keyLabel(key)}: ${num(part.value)} %`;
                  return (
                    <g key={key} onMouseMove={(e) => show(e, label)} onMouseLeave={hide}>
                      <rect x={x0 + 1} y={y} width={Math.max(0, w - 2)} height={18} fill={SERIES[i]} />
                      {w > 44 && <text x={x0 + w / 2} y={y + 13} textAnchor="middle" className="inside">{num(part.value, 0)} %</text>}
                    </g>
                  );
                })}
                {stack.parts.some((p) => p.value === null) &&
                  <text x={Math.min(x + 6, width - 60)} y={y + 13} className="tick">{t("withheld")}</text>}
              </g>
            );
          })}
        </svg>
        <Tooltip tip={tip} />
      </div>
    </Frame>
  );
}

export interface EventRow { period: number; estimate: number; low: number; high: number; treated_units: number | null }

/** Estimate and interval by period since entry. The dashed line is entry; one series, one hue. */
export function EventStudyChart({ title, subtitle, rows, xLabel }:
  { title: string; subtitle: string; rows: EventRow[]; xLabel: string }) {
  const { num } = useI18n();
  const [tip, show, hide] = useTip();
  const width = 640, height = 240, left = 52, right = 16, topPad = 14, bottom = 40;
  const values = [0, ...rows.flatMap((r) => [r.low, r.high])];
  const pad = (Math.max(...values) - Math.min(...values)) * 0.08 || 1;
  const yMin = Math.min(...values) - pad, yMax = Math.max(...values) + pad;
  const first = rows[0].period, last = rows[rows.length - 1].period;
  const px = (k: number) => left + 16 + ((k - first) / (last - first || 1)) * (width - left - right - 32);
  const py = (v: number) => topPad + ((yMax - v) / (yMax - yMin)) * (height - topPad - bottom);
  const name = (k: number) => (k > 0 ? `+${k}` : `${k}`);
  return (
    <Frame title={title} subtitle={subtitle}>
      <div className="plot">
        <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={title}>
          {[0, 1, 2, 3].map((i) => yMin + ((yMax - yMin) * i) / 3).map((tick) => (
            <g key={tick}>
              <line x1={left} x2={width - right} y1={py(tick)} y2={py(tick)} className="grid" />
              <text x={left - 6} y={py(tick) + 4} textAnchor="end" className="tick">{num(tick, 2)}</text>
            </g>))}
          <line x1={left} x2={width - right} y1={py(0)} y2={py(0)} className="axis" />
          <line x1={px(-0.5)} x2={px(-0.5)} y1={topPad} y2={height - bottom} className="axis" strokeDasharray="4 4" />
          {rows.map((r) => (
            <g key={r.period} onMouseLeave={hide}
               onMouseMove={(e) => show(e, `${xLabel} ${name(r.period)}: ${num(r.estimate, 2)} (${num(r.low, 2)}; ${num(r.high, 2)})`)}>
              <rect x={px(r.period) - 12} y={topPad} width={24} height={height - topPad - bottom} fill="transparent" />
              <line x1={px(r.period)} x2={px(r.period)} y1={py(r.low)} y2={py(r.high)} stroke={SERIES[0]} strokeWidth={2} />
              <circle cx={px(r.period)} cy={py(r.estimate)} r={4.5} fill={SERIES[0]} stroke="var(--surface)" strokeWidth={2} />
              <text x={px(r.period)} y={height - bottom + 16} textAnchor="middle" className="tick">{name(r.period)}</text>
            </g>))}
          <text x={(left + width - right) / 2} y={height - 4} textAnchor="middle" className="tick">{xLabel}</text>
        </svg>
        <Tooltip tip={tip} />
      </div>
    </Frame>
  );
}

export interface CutoffPoint { score: number; mean: number; units: number; entitled: boolean }

/** Mean outcome by group of units along the score. The entitled side is filled, the other hollow. */
export function CutoffChart({ title, subtitle, points, cutoff, xLabel, sides }:
  { title: string; subtitle: string; points: CutoffPoint[]; cutoff: number; xLabel: string; sides: [string, string] }) {
  const { num, t } = useI18n();
  const [tip, show, hide] = useTip();
  const width = 640, height = 240, left = 52, right = 16, topPad = 14, bottom = 40;
  const means = points.map((p) => p.mean), scores = [cutoff, ...points.map((p) => p.score)];
  const pad = (Math.max(...means) - Math.min(...means)) * 0.08 || 1;
  const yMin = Math.min(...means) - pad, yMax = Math.max(...means) + pad;
  const low = Math.min(...scores), span = Math.max(...scores) - low || 1;
  const px = (v: number) => left + 16 + ((v - low) / span) * (width - left - right - 32);
  const py = (v: number) => topPad + ((yMax - v) / (yMax - yMin)) * (height - topPad - bottom);
  const dot = (filled: boolean) => ({ fill: filled ? SERIES[0] : "var(--surface)", stroke: SERIES[0], strokeWidth: 2 });
  return (
    <Frame title={title} subtitle={subtitle} legend={
      <ul className="legend">{sides.map((side, i) => (
        <li key={side}><svg width="14" height="14" aria-hidden="true"><circle cx="7" cy="7" r="5" {...dot(i === 0)} /></svg> {side}</li>))}
      </ul>}>
      <div className="plot">
        <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={title}>
          {[0, 1, 2, 3].map((i) => yMin + ((yMax - yMin) * i) / 3).map((tick) => (
            <g key={tick}>
              <line x1={left} x2={width - right} y1={py(tick)} y2={py(tick)} className="grid" />
              <text x={left - 6} y={py(tick) + 4} textAnchor="end" className="tick">{num(tick, 2)}</text>
            </g>))}
          <line x1={px(cutoff)} x2={px(cutoff)} y1={topPad} y2={height - bottom} className="axis" strokeDasharray="4 4" />
          <text x={px(cutoff)} y={height - bottom + 16} textAnchor="middle" className="tick">{num(cutoff, 0)}</text>
          {points.map((p) => (
            <g key={p.score} onMouseLeave={hide}
               onMouseMove={(e) => show(e, `${xLabel} ${num(p.score, 0)}: ${num(p.mean, 2)} · ${p.units} ${t("units").toLowerCase()}`)}>
              <circle cx={px(p.score)} cy={py(p.mean)} r={12} fill="transparent" />
              <circle cx={px(p.score)} cy={py(p.mean)} r={5} {...dot(p.entitled)} />
            </g>))}
          <text x={(left + width - right) / 2} y={height - 4} textAnchor="middle" className="tick">{xLabel}</text>
        </svg>
        <Tooltip tip={tip} />
      </div>
    </Frame>
  );
}

export interface SeriesPoint { period: string; observed: number; comparison: number | null; difference: number | null; used: string }

/** An observed series (solid) and what it is compared with (dashed). The line marks the start. */
export function TwoLinesChart({ title, subtitle, points, start, names }:
  { title: string; subtitle: string; points: SeriesPoint[]; start: string; names: [string, string] }) {
  const { num } = useI18n();
  const [tip, show, hide] = useTip();
  const [at, setAt] = useState<number | null>(null);
  const width = 640, height = 250, left = 52, right = 16, topPad = 14, bottom = 30;
  const values = points.flatMap((p) => [p.observed, p.comparison]).filter((v): v is number => v !== null);
  const pad = (Math.max(...values) - Math.min(...values)) * 0.08 || 1;
  const yMin = Math.min(...values) - pad, yMax = Math.max(...values) + pad;
  const last = Math.max(points.length - 1, 1);
  const px = (i: number) => left + 8 + (i / last) * (width - left - right - 16);
  const py = (v: number) => topPad + ((yMax - v) / (yMax - yMin)) * (height - topPad - bottom);
  const begins = points.findIndex((p) => p.period >= start);
  const step = Math.max(1, Math.ceil(points.length / 9));
  const styles = [{ key: "observed", color: SERIES[0], dash: undefined }, { key: "comparison", color: SERIES[1], dash: "6 4" }] as const;
  // A period left out breaks the line.
  const path = (key: "observed" | "comparison") => points.map((p, i) => {
    const v = p[key], before = i > 0 ? points[i - 1][key] : null;
    return v === null ? "" : `${before === null ? "M" : "L"}${px(i).toFixed(1)},${py(v).toFixed(1)}`;
  }).join("");
  return (
    <Frame title={title} subtitle={subtitle} legend={
      <ul className="legend">{styles.map((s, i) => (
        <li key={s.key}><svg width="26" height="10" aria-hidden="true"><line x1="1" x2="25" y1="5" y2="5" stroke={s.color}
          strokeWidth={2} strokeDasharray={s.dash} /></svg> {names[i]}</li>))}
      </ul>}>
      <div className="plot">
        <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={title} onMouseLeave={() => { hide(); setAt(null); }}
             onMouseMove={(e) => {
               const box = e.currentTarget.getBoundingClientRect();
               const x = ((e.clientX - box.left) / box.width) * width;
               const i = Math.min(points.length - 1, Math.max(0, Math.round(((x - left - 8) / (width - left - right - 16)) * last)));
               const p = points[i];
               setAt(i);
               show(e, `${p.period} · ${names[0]}: ${num(p.observed, 2)}` + (p.comparison === null ? "" : ` · ${names[1]}: ${num(p.comparison, 2)}`));
             }}>
          {[0, 1, 2, 3].map((i) => yMin + ((yMax - yMin) * i) / 3).map((tick) => (
            <g key={tick}>
              <line x1={left} x2={width - right} y1={py(tick)} y2={py(tick)} className="grid" />
              <text x={left - 6} y={py(tick) + 4} textAnchor="end" className="tick">{num(tick, 1)}</text>
            </g>))}
          {begins > 0 && <line x1={px(begins - 0.5)} x2={px(begins - 0.5)} y1={topPad} y2={height - bottom} className="axis" strokeDasharray="2 3" />}
          {at !== null && <line x1={px(at)} x2={px(at)} y1={topPad} y2={height - bottom} className="grid" />}
          {styles.map((s) => <path key={s.key} d={path(s.key)} fill="none" stroke={s.color} strokeWidth={2}
            strokeDasharray={s.dash} strokeLinejoin="round" strokeLinecap="round" />)}
          {points.map((p, i) => i % step === 0 &&
            <text key={p.period} x={px(i)} y={height - bottom + 18} textAnchor="middle" className="tick">{p.period}</text>)}
        </svg>
        <Tooltip tip={tip} />
      </div>
    </Frame>
  );
}

const LEVELS = ["input", "activity", "output", "outcome", "impact"] as const;

const wrapped = (text: string, width = 24, lines = 5): string[] => {
  const out = [""];
  for (const word of text.split(/\s+/)) {
    const last = out[out.length - 1] ?? "";
    if (last && last.length + 1 + word.length > width) out.push(word);
    else out[out.length - 1] = `${last} ${word}`.trim();
  }
  return out.length > lines ? [...out.slice(0, lines - 1), `${(out[lines - 1] ?? "").slice(0, width - 1)}…`] : out;
};

/** Theory of change: a column per level, a box per element, an arrow per link. The table below it holds every word. */
/** The sign on a link, by state. With its dashes, it says the state without the colour. */
export const SIGN: Record<string, string> = { supported: "+", contradicted: "\u2212", mixed: "\u00b1", unsettled: "?", unexamined: "" };

export function TheoryChart({ title, subtitle, theory, states }: { title: string; subtitle: string; theory: Theory; states?: Record<string, string> }) {
  const { t, pick } = useI18n();
  const box = 172, gap = states ? 66 : 44, top = 40, line = 15;      // room for the sign on a link
  const columns = LEVELS.map((level) => ({ level, nodes: theory.nodes.filter((node) => node.level === level) }))
    .filter((column) => column.nodes.length > 0);
  const texts = new Map(theory.nodes.map((node) => [node.id, wrapped(pick(node.text))]));
  const tall = (id: string) => 26 + line * (texts.get(id)?.length ?? 1);
  const used = (nodes: { id: string }[]) => nodes.reduce((sum, node) => sum + tall(node.id) + 16, -16);
  const width = 24 + columns.length * box + (columns.length - 1) * gap;
  const height = top + Math.max(...columns.map((column) => used(column.nodes))) + 24;
  const place = new Map<string, { column: number; x: number; y: number }>();
  columns.forEach((column, index) => {
    let y = top + (height - top - 8 - used(column.nodes)) / 2;
    for (const node of column.nodes) { place.set(node.id, { column: index, x: 12 + index * (box + gap), y }); y += tall(node.id) + 16; }
  });
  const path = (source: string, target: string): string => {
    const a = place.get(source), b = place.get(target);
    if (!a || !b) return "";
    const from = a.y + tall(source) / 2, to = b.y + tall(target) / 2, start = a.x + box;
    if (a.column === b.column) return `M${start},${from} C${start + 26},${from} ${start + 26},${to} ${start + 2},${to}`;
    const end = b.x - 2, bend = (end - start) / 2;
    return `M${start},${from} C${start + bend},${from} ${end - bend},${to} ${end},${to}`;
  };
  return (
    <Frame title={title} subtitle={subtitle}>
      <div className="plot wide">
        <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label={title} style={{ minWidth: Math.min(width, 640) }}>
          <defs><marker id="arrow" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="10" markerHeight="10" markerUnits="userSpaceOnUse" orient="auto">
            <path d="M0,0 L8,4 L0,8 z" className="arrow-head" /></marker></defs>
          {columns.map((column, index) => (
            <text key={column.level} x={12 + index * (box + gap) + box / 2} y={20} textAnchor="middle" className="tick strong">
              {t(`level_${column.level}`)}</text>))}
          {theory.links.map((link) => {
            const state = states?.[`${link.source}>${link.target}`], a = place.get(link.source), b = place.get(link.target);
            const inside = a?.column === b?.column, x = (a?.x ?? 0) + box + (inside ? 20 : gap / 2);
            const y = ((a?.y ?? 0) + tall(link.source) / 2 + (b?.y ?? 0) + tall(link.target) / 2) / 2;
            return (
              <g key={`${link.source}-${link.target}`} data-state={state}>
                <path d={path(link.source, link.target)} className={`link link-${state ?? "plain"}`} markerEnd="url(#arrow)" />
                {state && SIGN[state] && <><circle cx={x} cy={y} r={9} className={`sign sign-${state}`} /><text x={x} y={y + 5} textAnchor="middle" className={`sign-text sign-${state}`}>{SIGN[state]}</text></>}
              </g>);
          })}
          {theory.nodes.map((node) => {
            const at = place.get(node.id);
            return at && (
              <g key={node.id}>
                <rect x={at.x} y={at.y} width={box} height={tall(node.id)} rx={6} className="node" />
                <text x={at.x + 10} y={at.y + 16} className="tick">{node.id}</text>
                {(texts.get(node.id) ?? []).map((said, row) => (
                  <text key={row} x={at.x + 10} y={at.y + 32 + line * row} className="node-text">{said}</text>))}
              </g>);
          })}
        </svg>
      </div>
    </Frame>
  );
}
