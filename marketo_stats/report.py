"""Render a MonthlyStats object as a standalone HTML dashboard."""

from __future__ import annotations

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
