// A chart taken away as SVG or PNG, drawn by the browser from the chart on screen, without a library. The picture travels
// alone: it carries its title, its source and its state inside the image.
import { createContext, useContext, useRef, useState, type ReactNode } from "react";
import { api } from "./api";
import { useI18n } from "./i18n";

/** Where a chart comes from. Without it, a chart is not taken away: there is nothing to say of its source. */
export interface Origin {
  run: number; source: string; reviewed: string | null;
  /** The result that the chart shows: its status, and what it must be read with. */
  result?: { id: string; status: string; mention: string };
}
export const Origins = createContext<Origin | null>(null);

const NS = "http://www.w3.org/2000/svg", FONT = "Arial, Helvetica, sans-serif", SCALE = 3;
const KEPT = ["fill", "stroke", "stroke-width", "stroke-dasharray", "stroke-linecap", "stroke-linejoin", "font-size", "font-weight", "text-anchor", "opacity"];

const pen = document.createElement("canvas").getContext("2d");
const wide = (text: string, size: number, bold = false): number => {
  if (!pen) return text.length * size * 0.55;
  pen.font = `${bold ? "bold " : ""}${size}px ${FONT}`;
  return pen.measureText(text).width;
};
const lines = (text: string, size: number, width: number, bold = false): string[] => {
  const out: string[] = [];
  for (const word of text.split(/\s+/).filter(Boolean)) {
    const last = out[out.length - 1];
    if (last !== undefined && wide(`${last} ${word}`, size, bold) <= width) out[out.length - 1] = `${last} ${word}`;
    else out.push(word);
  }
  return out;
};

const element = (name: string, attributes: Record<string, string | number>, text?: string): SVGElement => {
  const made = document.createElementNS(NS, name);
  for (const [key, value] of Object.entries(attributes)) made.setAttribute(key, String(value));
  if (text !== undefined) made.textContent = text;
  return made;
};

/** A copy that no longer needs the style sheet: each shape keeps the colours and sizes that it has here. */
function copy(drawn: SVGElement): SVGElement {
  const made = drawn.cloneNode(true) as SVGElement;
  const from = [drawn, ...drawn.querySelectorAll<SVGElement>("*")], to = [made, ...made.querySelectorAll<SVGElement>("*")];
  from.forEach((shape, i) => {
    const style = getComputedStyle(shape), target = to[i];
    if (!target) return;
    for (const name of KEPT) { const value = style.getPropertyValue(name); if (value) target.setAttribute(name, value); }
    for (const name of [...target.getAttributeNames()]) if (name === "class" || name === "style" || name.startsWith("data-") || name.startsWith("aria-")) target.removeAttribute(name);
  });
  for (const shape of [...made.querySelectorAll("[fill='rgba(0, 0, 0, 0)']")]) if (shape.tagName === "rect" || shape.tagName === "circle") shape.remove();
  return made;
}

/** The whole picture: title, legend, chart, state, source. */
function compose(figure: HTMLElement, title: string, subtitle: string, notes: { text: string; strong: boolean }[]): { svg: string; width: number; height: number } {
  const root = document.documentElement;
  root.classList.add("light-picture");              // a picture goes on paper: always the light colours
  try {
    const chart = figure.querySelector<SVGSVGElement>("[data-drawing] > svg");
    if (!chart) throw new Error("no drawing");
    const box = chart.viewBox.baseVal, width = Math.max(640, box.width) + 48, inner = width - 48;
    const ink = getComputedStyle(root).getPropertyValue("--ink").trim(), soft = getComputedStyle(root).getPropertyValue("--ink-2").trim(), paper = getComputedStyle(root).getPropertyValue("--surface").trim();
    const out = element("svg", { xmlns: NS, "font-family": FONT });
    out.append(element("title", {}, title), element("rect", { x: 0, y: 0, width: "100%", height: "100%", fill: paper }));
    let y = 14;
    const say = (text: string, size: number, fill: string, bold = false) => {
      for (const line of lines(text, size, inner, bold)) { y += size * 1.35; out.append(element("text", { x: 24, y, "font-size": size, fill, ...(bold ? { "font-weight": "bold" } : {}) }, line)); }
    };
    say(title, 16, ink, true);
    if (subtitle) say(subtitle, 12, soft);
    y += 14;
    let x = 24;
    const items = [...figure.querySelectorAll<HTMLElement>("[data-legend] li")];
    for (const item of items) {
      const drawn = item.querySelector<SVGSVGElement>("svg"), swatch = item.querySelector<HTMLElement>(".swatch"), text = (item.textContent ?? "").trim();
      // The sign drawn inside a sample is part of its text: it is not said twice.
      const said = drawn ? text.slice((drawn.textContent ?? "").length).trim() : text;
      const size = drawn ? { w: drawn.width.baseVal.value, h: drawn.height.baseVal.value } : { w: 10, h: 10 };
      const needed = size.w + 6 + wide(said, 12) + 18;
      if (x + needed > width - 24 && x > 24) { x = 24; y += 22; }
      if (drawn) { const made = copy(drawn); made.setAttribute("x", String(x)); made.setAttribute("y", String(y + 8 - size.h / 2)); made.setAttribute("width", String(size.w)); made.setAttribute("height", String(size.h)); out.append(made); }
      else if (swatch) out.append(element("rect", { x, y: y + 3, width: 10, height: 10, rx: 2, fill: getComputedStyle(swatch).backgroundColor }));
      out.append(element("text", { x: x + size.w + 6, y: y + 12, "font-size": 12, fill: soft }, said));
      x += needed;
    }
    if (items.length > 0) y += 26;
    // A small drawing is not enlarged until its letters are larger than the title.
    const made = copy(chart), across = Math.min(inner, box.width * 1.25), tall = (across * box.height) / box.width;
    for (const [name, value] of Object.entries({ x: 24 + (inner - across) / 2, y, width: across, height: tall })) made.setAttribute(name, String(value));
    out.append(made);
    y += tall + 6;
    out.append(element("line", { x1: 24, x2: width - 24, y1: y, y2: y, stroke: soft, "stroke-width": 0.5 }));
    for (const note of notes) say(note.text, 11, note.strong ? ink : soft, note.strong);
    y += 16;
    for (const [name, value] of Object.entries({ width, height: y, viewBox: `0 0 ${width} ${y}` })) out.setAttribute(name, String(value));
    return { svg: new XMLSerializer().serializeToString(out), width, height: y };
  } finally { root.classList.remove("light-picture"); }
}

async function png(svg: string, width: number, height: number): Promise<Blob> {
  const image = new Image();
  image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
  await image.decode();
  const canvas = document.createElement("canvas");
  canvas.width = width * SCALE; canvas.height = height * SCALE;
  const brush = canvas.getContext("2d");
  if (!brush) throw new Error("no canvas");
  brush.scale(SCALE, SCALE);
  brush.drawImage(image, 0, 0, width, height);
  return await new Promise((done, failed) => canvas.toBlob((blob) => (blob ? done(blob) : failed(new Error("no picture"))), "image/png"));
}

function save(blob: Blob, name: string) {
  const link = document.createElement("a"), address = URL.createObjectURL(blob);
  link.href = address; link.download = name;
  document.body.append(link); link.click(); link.remove();
  setTimeout(() => URL.revokeObjectURL(address), 10_000);
}

/** A figure that can be taken away. `quiet`: the title is for the picture, the page says it already. */
export function Picture({ title, subtitle, legend, quiet = false, children }:
  { title: string; subtitle: string; legend?: ReactNode; quiet?: boolean; children: ReactNode }) {
  const { t, tk, day } = useI18n();
  const origin = useContext(Origins), figure = useRef<HTMLElement>(null);
  const [error, setError] = useState("");
  const take = async (kind: "svg" | "png") => {
    if (!origin || !figure.current) return;
    setError("");
    const { result } = origin, today = day(new Date().toISOString().slice(0, 10));
    const state = result ? tk("picture_", ["validated", "not_credible", "rejected"].includes(result.status) ? result.status : "candidate")
      : origin.reviewed ? t("pictureReviewed", { who: origin.reviewed }) : t("picture_candidate");
    try {
      const { svg, width, height } = compose(figure.current, title, subtitle, [
        { text: state, strong: true }, ...(result?.mention ? [{ text: `${result.id}. ${result.mention}`, strong: false }] : []),
        { text: t("pictureSource", { source: origin.source, date: today }), strong: false }]);
      const blob = kind === "svg" ? new Blob([svg], { type: "image/svg+xml" }) : await png(svg, width, height);
      await api.takePicture(origin.run, { chart: title.slice(0, 200), kind, result: result?.id ?? "" });
      const slug = (result?.id ?? title).normalize("NFKD").replace(/[^A-Za-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 60);
      save(blob, `run${origin.run}_${slug}.${kind}`);
    } catch (caught) { setError((caught as Error).message); }
  };
  return (
    <figure className={quiet ? "chart quiet" : "chart"} ref={figure} data-testid="picture">
      {!quiet && <figcaption><strong>{title}</strong><span>{subtitle}</span></figcaption>}
      {legend && <div data-legend>{legend}</div>}
      {children}
      {origin && <p className="take"><span>{t("takePicture")}</span>
        {(["png", "svg"] as const).map((kind) => <button key={kind} type="button" className="link" data-testid={`take-${kind}`} onClick={() => void take(kind)}>{kind.toUpperCase()}</button>)}
        {error && <span className="error" role="alert">{error}</span>}</p>}
    </figure>
  );
}
