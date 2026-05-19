"""Command line entry point.

  python -m marketo_stats --month 2026-04
  python -m marketo_stats --from 2026-01 --to 2026-06
  python -m marketo_stats --demo --from 2026-01 --to 2026-06

Prefer the graphical app if you don't want to use a terminal:
  double-click "Marketo Stats.pyw"  (or: python -m marketo_stats.gui)
"""

from __future__ import annotations

import argparse
import sys
from datetime import date

from .client import MarketoClient
from .config import Config
from .report import render
from .stats import MonthlyStats, gather_range, month_range


def _demo_series(months: list[tuple[int, int]]) -> list[MonthlyStats]:
    out: list[MonthlyStats] = []
    base = 1100
    for i, (y, m) in enumerate(months):
        wobble = (i * 37) % 11
        out.append(
            MonthlyStats(
                year=y,
                month=m,
                new_contacts=base + i * 45 + wobble * 10,
                new_accounts=180 + i * 6 + wobble,
                unsubscribes=40 + (i * 3) % 17,
                marketable_contacts=17500 + i * 220,
                brochure_downloads=300 + (i * 29) % 140,
                deals={"New Linac": 6 + i % 5, "New SGRT Purchase": 3 + (i * 2) % 6},
                notes=["Demo data — not from a live Marketo instance."],
            )
        )
    return out


def _parse_month(value: str) -> tuple[int, int]:
    try:
        y, m = value.split("-")
        y, m = int(y), int(m)
        if not 1 <= m <= 12:
            raise ValueError
        return y, m
    except ValueError:
        raise SystemExit(f"Invalid month '{value}', expected YYYY-MM")


def _default_name(months: list[tuple[int, int]]) -> str:
    first = f"{months[0][0]:04d}-{months[0][1]:02d}"
    if len(months) == 1:
        return f"marketo_stats_{first}.html"
    last = f"{months[-1][0]:04d}-{months[-1][1]:02d}"
    return f"marketo_stats_{first}_to_{last}.html"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="marketo_stats")
    today = date.today()
    pm = today.replace(day=1)
    pm = pm.replace(year=pm.year - 1, month=12) if pm.month == 1 else pm.replace(
        month=pm.month - 1
    )
    prev = f"{pm.year:04d}-{pm.month:02d}"

    parser.add_argument("--month", help="Single month, YYYY-MM")
    parser.add_argument("--from", dest="start", help="Range start month, YYYY-MM")
    parser.add_argument("--to", dest="end", help="Range end month, YYYY-MM")
    parser.add_argument("--config", default="config.json", help="Path to config JSON")
    parser.add_argument(
        "-o", "--output", help="Output HTML file (default includes the year/month)"
    )
    parser.add_argument(
        "--demo", action="store_true", help="Render sample data without calling Marketo"
    )
    args = parser.parse_args(argv)

    if args.month:
        sy, sm = _parse_month(args.month)
        ey, em = sy, sm
    elif args.start or args.end:
        sy, sm = _parse_month(args.start or args.end)
        ey, em = _parse_month(args.end or args.start)
    else:
        sy, sm = _parse_month(prev)
        ey, em = sy, sm

    months = list(month_range(sy, sm, ey, em))
    output = args.output or _default_name(months)

    if args.demo:
        series = _demo_series(months)
    else:
        cfg = Config.load(args.config)
        cfg.require_connection()
        client = MarketoClient(cfg.base_url, cfg.client_id, cfg.client_secret)
        series = gather_range(client, cfg, sy, sm, ey, em, progress=print)

    with open(output, "w", encoding="utf-8") as fh:
        fh.write(render(series))

    print(f"Wrote {output}")
    for s in series:
        print(
            f"  {s.month_label}: new_contacts={s.new_contacts} "
            f"new_accounts={s.new_accounts} unsubscribes={s.unsubscribes} "
            f"marketable={s.marketable_contacts} deals={s.total_new_deals} "
            f"brochure_downloads={s.brochure_downloads}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
