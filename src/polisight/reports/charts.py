"""Static figures of the reports, drawn as inline SVG.

No library, no script, no external font: the figure is part of the document and prints
as it displays. Each figure is drawn from a table that passed the disclosure gate, and
the same numbers are in the table next to it.
"""

from __future__ import annotations

from html import escape
from typing import Any

# Categorical colours in a fixed order, with the ink that is legible on each.
SERIES = [("#257de0", "#ffffff"), ("#f47230", "#191919"), ("#00b894", "#191919"),
          ("#f2a600", "#191919"), ("#ee7fac", "#191919"), ("#008a17", "#ffffff"),
          ("#6a4ce2", "#ffffff"), ("#ec4647", "#ffffff")]
MAX_SERIES = len(SERIES)
TEXT, MUTED, GRID, SURFACE, WITHHELD = "#191919", "#666666", "#dddddd", "#ffffff", "#e6e6e6"
FONT = "font-family=\"system-ui, -apple-system, 'Segoe UI', sans-serif\""


def _open(width: int, height: int, label: str) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            f'width="{width}" height="{height}" role="img" aria-label="{escape(label, quote=True)}" '
            f'{FONT}><rect width="{width}" height="{height}" fill="{SURFACE}"/>')


def _text(x: float, y: float, content: str, *, anchor: str = "start", fill: str = TEXT,
          size: int = 12, weight: str = "normal") -> str:
    return (f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" fill="{fill}" '
            f'font-size="{size}" font-weight="{weight}">{escape(content)}</text>')


def _bar(x: float, y: float, width: float, height: float, fill: str) -> str:
    """A bar anchored on the left baseline, rounded at its data end."""
    if width <= 0:
        return ""
    r = min(4.0, width, height / 2)
    return (f'<path d="M{x:.1f},{y:.1f} h{width - r:.1f} a{r:.1f},{r:.1f} 0 0 1 {r:.1f},{r:.1f} '
            f'v{height - 2 * r:.1f} a{r:.1f},{r:.1f} 0 0 1 -{r:.1f},{r:.1f} h-{width - r:.1f} z" '
            f'fill="{fill}"/>')


def horizontal_bars(rows: list[tuple[str, float]], *, label: str, maximum: float = 1.0,
                    digits: int = 3, highlight: str | None = None) -> str:
    """One bar per row on a common baseline, one hue; the value is written at the bar's end."""
    width, left, right, top, step, thickness = 640, 150, 70, 12, 30, 16
    height = top + step * len(rows) + 28
    plot = width - left - right
    parts = [_open(width, height, label)]
    for tick in (0.0, 0.25, 0.5, 0.75, 1.0):
        x = left + plot * tick
        parts.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{height - 24}" '
                     f'stroke="{GRID}" stroke-width="1"/>')
        parts.append(_text(x, height - 8, f"{maximum * tick:g}", anchor="middle", fill=MUTED,
                           size=11))
    for i, (name, value) in enumerate(rows):
        y = top + step * i + (step - thickness) / 2
        parts.append(_text(left - 10, y + thickness - 4, name, anchor="end",
                           weight="bold" if name == highlight else "normal"))
        parts.append(_bar(left, y, plot * max(0.0, min(value / maximum, 1.0)), thickness,
                          SERIES[0][0]))
        parts.append(_text(left + plot * max(0.0, min(value / maximum, 1.0)) + 6, y + thickness - 4,
                           f"{value:.{digits}f}", fill=TEXT, size=11))
    return "".join(parts) + "</svg>"


def stacked_shares(rows: list[tuple[str, list[float | None]]], series: list[str], *, label: str,
                   withheld_label: str) -> str:
    """One bar per row, split into the shares of each series (in %).

    A share that is withheld is not drawn: what remains of the bar is shown in grey and
    named in the legend, so that no length stands for a withheld cell alone.
    """
    width, left, right, step, thickness = 640, 110, 20, 34, 22
    any_withheld = any(value is None for _, values in rows for value in values)
    legend = [*series, withheld_label] if any_withheld else list(series)
    per_line = 4
    legend_lines = (len(legend) + per_line - 1) // per_line
    top = 14 + 20 * legend_lines
    height = top + step * len(rows) + 30
    plot = width - left - right
    parts = [_open(width, height, label)]
    for i, name in enumerate(legend):
        x = left + (i % per_line) * (plot / per_line)
        y: float = 8 + 20 * (i // per_line)
        fill = WITHHELD if any_withheld and i == len(legend) - 1 else SERIES[i][0]
        parts.append(f'<rect x="{x:.1f}" y="{y}" width="12" height="12" rx="3" fill="{fill}"/>')
        parts.append(_text(x + 18, y + 10.5, name, size=11))
    for tick in (0, 25, 50, 75, 100):
        x = left + plot * tick / 100
        parts.append(f'<line x1="{x:.1f}" y1="{top}" x2="{x:.1f}" y2="{height - 26}" '
                     f'stroke="{GRID}" stroke-width="1"/>')
        parts.append(_text(x, height - 10, f"{tick} %", anchor="middle", fill=MUTED, size=11))
    for i, (name, values) in enumerate(rows):
        y = top + step * i + (step - thickness) / 2
        parts.append(_text(left - 10, y + thickness - 6, name, anchor="end"))
        x = float(left)
        for j, value in enumerate(values):
            if value is None or value <= 0:
                continue
            w = plot * value / 100
            fill, ink = SERIES[j]
            parts.append(f'<rect x="{x + 1:.1f}" y="{y:.1f}" width="{max(w - 2, 0.5):.1f}" '
                         f'height="{thickness}" rx="4" fill="{fill}"/>')
            if w >= 34:
                parts.append(_text(x + 7, y + thickness - 6.5, f"{value:.0f} %", fill=ink, size=11))
            x += w
        rest = left + plot - x
        if any(value is None for value in values) and rest > 1:
            parts.append(f'<rect x="{x + 1:.1f}" y="{y:.1f}" width="{max(rest - 2, 0.5):.1f}" '
                         f'height="{thickness}" rx="4" fill="{WITHHELD}"/>')
    return "".join(parts) + "</svg>"


def _scale(values: list[float]) -> tuple[float, float, list[float]]:
    """Range of an axis and its four ticks."""
    bottom, top = min(values), max(values)
    pad = (top - bottom) * 0.08 or 1.0
    bottom, top = bottom - pad, top + pad
    return bottom, top, [bottom + (top - bottom) * i / 3 for i in range(4)]


def event_study(rows: list[dict[str, float]], *, label: str, x_label: str) -> str:
    """Estimate and interval by period since entry; entry is the dashed line."""
    width, height, left, right, top, bottom = 640, 260, 56, 16, 14, 44
    low, high, ticks = _scale([0.0, *(r["low"] for r in rows), *(r["high"] for r in rows)])
    first, last = rows[0]["period"], rows[-1]["period"]
    span = max(last - first, 1)

    def x(k: float) -> float:
        return left + 14 + (k - first) / span * (width - left - right - 28)

    def y(v: float) -> float:
        return top + (high - v) / (high - low) * (height - top - bottom)

    parts = [_open(width, height, label)]
    for tick in ticks:
        parts.append(f'<line x1="{left}" y1="{y(tick):.1f}" x2="{width - right}" y2="{y(tick):.1f}" '
                     f'stroke="{GRID}"/>')
        parts.append(_text(left - 8, y(tick) + 4, f"{tick:.2f}", anchor="end", fill=MUTED, size=11))
    parts.append(f'<line x1="{left}" y1="{y(0):.1f}" x2="{width - right}" y2="{y(0):.1f}" stroke="{MUTED}"/>')
    entry = x(-0.5)
    parts.append(f'<line x1="{entry:.1f}" y1="{top}" x2="{entry:.1f}" y2="{height - bottom}" '
                 f'stroke="{MUTED}" stroke-dasharray="4 4"/>')
    for r in rows:
        at = x(r["period"])
        parts.append(f'<line x1="{at:.1f}" y1="{y(r["low"]):.1f}" x2="{at:.1f}" y2="{y(r["high"]):.1f}" '
                     f'stroke="{SERIES[0][0]}" stroke-width="2"/>')
        parts.append(f'<circle cx="{at:.1f}" cy="{y(r["estimate"]):.1f}" r="4" fill="{SERIES[0][0]}"/>')
        parts.append(_text(at, height - bottom + 16, f"{r['period']:+.0f}" if r["period"] else "0",
                           anchor="middle", fill=MUTED, size=11))
    parts.append(_text((left + width - right) / 2, height - 8, x_label, anchor="middle", fill=MUTED, size=11))
    return "".join(parts) + "</svg>"


def cutoff_plot(points: list[dict[str, float]], cutoff: float, *, label: str, x_label: str,
                sides: tuple[str, str]) -> str:
    """Mean outcome by bin of the score. The side that is entitled is filled, the other hollow."""
    width, height, left, right, top, bottom = 640, 270, 56, 16, 34, 44
    low, high, ticks = _scale([p["mean"] for p in points])
    scores = [p["score"] for p in points] + [cutoff]
    first, span = min(scores), (max(scores) - min(scores)) or 1.0

    def x(v: float) -> float:
        return left + 14 + (v - first) / span * (width - left - right - 28)

    def y(v: float) -> float:
        return top + (high - v) / (high - low) * (height - top - bottom)

    colour = SERIES[0][0]
    parts = [_open(width, height, label)]
    for i, (name, fill) in enumerate(zip(sides, (colour, SURFACE), strict=True)):
        parts.append(f'<circle cx="{left + 10 + 200 * i}" cy="14" r="5" fill="{fill}" stroke="{colour}" '
                     f'stroke-width="2"/>')
        parts.append(_text(left + 22 + 200 * i, 18, name, size=11))
    for tick in ticks:
        parts.append(f'<line x1="{left}" y1="{y(tick):.1f}" x2="{width - right}" y2="{y(tick):.1f}" '
                     f'stroke="{GRID}"/>')
        parts.append(_text(left - 8, y(tick) + 4, f"{tick:.2f}", anchor="end", fill=MUTED, size=11))
    parts.append(f'<line x1="{x(cutoff):.1f}" y1="{top}" x2="{x(cutoff):.1f}" y2="{height - bottom}" '
                 f'stroke="{MUTED}" stroke-dasharray="4 4"/>')
    parts.append(_text(x(cutoff), height - bottom + 16, f"{cutoff:g}", anchor="middle", fill=MUTED, size=11))
    for p in points:
        parts.append(f'<circle cx="{x(p["score"]):.1f}" cy="{y(p["mean"]):.1f}" r="5" '
                     f'fill="{colour if p["entitled"] else SURFACE}" stroke="{colour}" stroke-width="2"/>')
    parts.append(_text((left + width - right) / 2, height - 8, x_label, anchor="middle", fill=MUTED, size=11))
    return "".join(parts) + "</svg>"


def two_lines(points: list[dict[str, Any]], start: str, *, label: str, names: tuple[str, str]) -> str:
    """An observed series (solid) and what it is compared with (dashed). The policy starts at the
    vertical line."""
    width, height, left, right, top, bottom = 640, 270, 56, 16, 34, 34
    seen = [p[k] for p in points for k in ("observed", "comparison") if p[k] is not None]
    low, high, ticks = _scale(seen)
    last = max(len(points) - 1, 1)

    def x(i: float) -> float:
        return left + 8 + i / last * (width - left - right - 16)

    def y(v: float) -> float:
        return top + (high - v) / (high - low) * (height - top - bottom)

    parts = [_open(width, height, label)]
    styles = ((names[0], "observed", SERIES[0][0], ""), (names[1], "comparison", SERIES[1][0], "6 4"))
    for i, (name, _, colour, dash) in enumerate(styles):
        at = left + 10 + 250 * i
        parts.append(f'<line x1="{at}" y1="14" x2="{at + 24}" y2="14" stroke="{colour}" stroke-width="2"'
                     + (f' stroke-dasharray="{dash}"' if dash else "") + "/>")
        parts.append(_text(at + 30, 18, name, size=11))
    for tick in ticks:
        parts.append(f'<line x1="{left}" y1="{y(tick):.1f}" x2="{width - right}" y2="{y(tick):.1f}" '
                     f'stroke="{GRID}"/>')
        parts.append(_text(left - 8, y(tick) + 4, f"{tick:.2f}", anchor="end", fill=MUTED, size=11))
    at = next((i for i, p in enumerate(points) if p["period"] >= start), last)
    parts.append(f'<line x1="{x(at - 0.5):.1f}" y1="{top}" x2="{x(at - 0.5):.1f}" y2="{height - bottom}" '
                 f'stroke="{MUTED}" stroke-dasharray="2 3"/>')
    for _, key, colour, dash in styles:
        # A period left out breaks the line.
        stretch: list[str] = []
        for i, p in enumerate([*points, {key: None}]):
            if p[key] is not None:
                stretch.append(f"{x(i):.1f},{y(p[key]):.1f}")
            elif stretch:
                parts.append(f'<polyline points="{" ".join(stretch)}" fill="none" stroke="{colour}" '
                             f'stroke-width="2" stroke-linejoin="round" stroke-linecap="round"'
                             + (f' stroke-dasharray="{dash}"' if dash else "") + "/>")
                stretch = []
    step = max(1, -(-len(points) // 9))
    for i in range(0, len(points), step):
        parts.append(_text(x(i), height - bottom + 18, str(points[i]["period"]), anchor="middle", fill=MUTED,
                           size=11))
    return "".join(parts) + "</svg>"
