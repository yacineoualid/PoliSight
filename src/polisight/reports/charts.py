"""Static figures of the reports, drawn as inline SVG.

No library, no script, no external font: the figure is part of the document and prints
as it displays. Each figure is drawn from a table that passed the disclosure gate, and
the same numbers are in the table next to it.
"""

from __future__ import annotations

from html import escape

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
