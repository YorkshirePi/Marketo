"""Render a MonthlyStats object as a standalone HTML dashboard."""

from __future__ import annotations

import calendar
import html
from datetime import datetime

from .stats import MonthlyStats

_CSS = """
:root{--bg:#0f172a;--card:#1e293b;--accent:#38bdf8;--text:#e2e8f0;
--muted:#94a3b8;--good:#34d399}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;
background:var(--bg);color:var(--text);padding:48px 20px;line-height:1.5}
.wrap{max-width:1000px;margin:0 auto}
header{margin-bottom:8px}
h1{font-size:28px;font-weight:700}
.sub{color:var(--muted);margin-bottom:36px;font-size:15px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));
gap:18px}
.card{background:var(--card);border-radius:14px;padding:24px;
border:1px solid #334155}
.card .num{font-size:40px;font-weight:700;color:var(--accent)}
.card .lbl{color:var(--muted);font-size:14px;margin-top:6px;
text-transform:uppercase;letter-spacing:.04em}
.deals{margin-top:34px;background:var(--card);border:1px solid #334155;
border-radius:14px;padding:24px}
.deals h2{font-size:18px;margin-bottom:16px}
.deal-row{display:flex;justify-content:space-between;padding:10px 0;
border-bottom:1px solid #334155}
.deal-row:last-child{border-bottom:none}
.deal-row .v{color:var(--good);font-weight:700}
.notes{margin-top:30px;font-size:13px;color:var(--muted)}
.notes li{margin-left:18px}
footer{margin-top:40px;color:var(--muted);font-size:12px;text-align:center}
.chart{background:var(--card);border:1px solid #334155;border-radius:14px;
padding:20px 22px;margin-top:18px}
.chart h2{font-size:16px;margin-bottom:6px}
.chart .tot{color:var(--muted);font-size:13px;margin-bottom:10px}
.chart svg{width:100%;height:auto;display:block}
table{width:100%;border-collapse:collapse;margin-top:18px;font-size:14px;
background:var(--card);border:1px solid #334155;border-radius:14px;
overflow:hidden}
th,td{padding:10px 12px;text-align:right;border-bottom:1px solid #334155}
th:first-child,td:first-child{text-align:left}
thead th{color:var(--accent);font-size:12px;text-transform:uppercase;
letter-spacing:.04em}
tbody tr:last-child td{border-bottom:none}
"""


def _card(num: int, label: str) -> str:
    return (
        f'<div class="card"><div class="num">{num:,}</div>'
        f'<div class="lbl">{html.escape(label)}</div></div>'
    )


def render_html(stats: MonthlyStats) -> str:
    cards = "".join(
        [
            _card(stats.new_contacts, "New contacts"),
            _card(stats.new_accounts, "New accounts"),
            _card(stats.marketable_contacts, "Contacts we can market to"),
            _card(stats.unsubscribes, "Unsubscribes"),
            _card(stats.total_new_deals, "New deals identified"),
            _card(stats.brochure_downloads, "Brochure downloads"),
        ]
    )

    if stats.deals:
        deal_rows = "".join(
            f'<div class="deal-row"><span>{html.escape(name)}</span>'
            f'<span class="v">{count:,}</span></div>'
            for name, count in stats.deals.items()
        )
        deals_block = f'<div class="deals"><h2>New deals identified</h2>{deal_rows}</div>'
    else:
        deals_block = ""

    if stats.notes:
        notes = "".join(f"<li>{html.escape(n)}</li>" for n in stats.notes)
        notes_block = f'<div class="notes"><strong>Notes</strong><ul>{notes}</ul></div>'
    else:
        notes_block = ""

    generated = datetime.now().strftime("%Y-%m-%d %H:%M")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Marketo Monthly Stats — {html.escape(stats.month_label)}</title>
<style>{_CSS}</style></head>
<body><div class="wrap">
<header><h1>Team Key Statistics</h1></header>
<div class="sub">{html.escape(stats.month_label)} &middot; source: Adobe Marketo</div>
<div class="grid">{cards}</div>
{deals_block}
{notes_block}
<footer>Generated {generated} by marketo_stats</footer>
</div></body></html>"""


def _nice_max(value: int) -> int:
    if value <= 0:
        return 1
    import math

    exp = math.floor(math.log10(value))
    base = 10 ** exp
    for mult in (1, 2, 2.5, 5, 10):
        if value <= mult * base:
            return int(mult * base)
    return int(10 * base)


def _bar_chart(title: str, labels: list[str], values: list[int]) -> str:
    W, H = 880, 280
    pad_l, pad_r, pad_t, pad_b = 52, 16, 16, 52
    plot_w = W - pad_l - pad_r
    plot_h = H - pad_t - pad_b
    top = _nice_max(max(values) if values else 1)
    n = max(len(values), 1)
    slot = plot_w / n
    bw = min(slot * 0.6, 70)

    parts = [f'<svg viewBox="0 0 {W} {H}" role="img" '
             f'aria-label="{html.escape(title)} bar chart">']
    # horizontal gridlines + y labels
    for g in range(5):
        gv = top * g / 4
        y = pad_t + plot_h - (gv / top) * plot_h
        parts.append(
            f'<line x1="{pad_l}" y1="{y:.1f}" x2="{W - pad_r}" y2="{y:.1f}" '
            f'stroke="#334155" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{pad_l - 8}" y="{y + 4:.1f}" fill="#94a3b8" '
            f'font-size="11" text-anchor="end">{int(round(gv)):,}</text>'
        )
    # bars
    for i, (lab, val) in enumerate(zip(labels, values)):
        cx = pad_l + slot * i + slot / 2
        bh = (val / top) * plot_h if top else 0
        x = cx - bw / 2
        y = pad_t + plot_h - bh
        parts.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" '
            f'height="{bh:.1f}" rx="3" fill="#38bdf8"/>'
        )
        parts.append(
            f'<text x="{cx:.1f}" y="{y - 6:.1f}" fill="#e2e8f0" '
            f'font-size="11" text-anchor="middle">{val:,}</text>'
        )
        parts.append(
            f'<text x="{cx:.1f}" y="{H - pad_b + 18:.1f}" fill="#94a3b8" '
            f'font-size="11" text-anchor="middle">{html.escape(lab)}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


def _short_label(s: MonthlyStats) -> str:
    return f"{calendar.month_abbr[s.month]} {str(s.year)[2:]}"


def render_trends(series: list[MonthlyStats]) -> str:
    labels = [_short_label(s) for s in series]
    period = f"{series[0].month_label} – {series[-1].month_label}"

    measures = [
        ("New contacts", [s.new_contacts for s in series]),
        ("New accounts", [s.new_accounts for s in series]),
        ("Contacts we can market to", [s.marketable_contacts for s in series]),
        ("Unsubscribes", [s.unsubscribes for s in series]),
        ("New deals identified", [s.total_new_deals for s in series]),
        ("Brochure downloads", [s.brochure_downloads for s in series]),
    ]
    # Per-deal trend lines, if any deals are configured.
    deal_names: list[str] = []
    for s in series:
        for name in s.deals:
            if name not in deal_names:
                deal_names.append(name)
    for name in deal_names:
        measures.append(
            (f"Deals: {name}", [s.deals.get(name, 0) for s in series])
        )

    charts = "".join(
        f'<div class="chart"><h2>{html.escape(t)}</h2>'
        f'<div class="tot">Total over period: {sum(v):,}</div>'
        f"{_bar_chart(t, labels, v)}</div>"
        for t, v in measures
    )

    head = "".join(f"<th>{html.escape(l)}</th>" for l in labels)
    rows = "".join(
        f"<tr><td>{html.escape(t)}</td>"
        + "".join(f"<td>{x:,}</td>" for x in v)
        + "</tr>"
        for t, v in measures
    )

    notes: list[str] = []
    for s in series:
        for nlabel in s.notes:
            tagged = f"{s.month_label}: {nlabel}"
            if tagged not in notes:
                notes.append(tagged)
    if notes:
        items = "".join(f"<li>{html.escape(x)}</li>" for x in notes[:12])
        more = "" if len(notes) <= 12 else f"<li>… and {len(notes) - 12} more</li>"
        notes_block = (
            f'<div class="notes"><strong>Notes</strong>'
            f"<ul>{items}{more}</ul></div>"
        )
    else:
        notes_block = ""

    generated = datetime.now().strftime("%Y-%m-%d %H:%M")
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Marketo Monthly Stats — {html.escape(period)}</title>
<style>{_CSS}</style></head>
<body><div class="wrap">
<header><h1>Team Key Statistics</h1></header>
<div class="sub">{html.escape(period)} &middot; source: Adobe Marketo</div>
{charts}
<table><thead><tr><th>Measure</th>{head}</tr></thead>
<tbody>{rows}</tbody></table>
{notes_block}
<footer>Generated {generated} by marketo_stats</footer>
</div></body></html>"""


def render(series: list[MonthlyStats]) -> str:
    """Single month -> card view; multiple months -> graphed trend view."""
    if len(series) == 1:
        return render_html(series[0])
    return render_trends(series)
