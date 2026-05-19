"""Command line entry point.

  python -m marketo_stats --month 2024-03 --config config.json -o report.html
  python -m marketo_stats --demo -o sample.html      # no credentials needed
"""

from __future__ import annotations

import argparse
import sys
from datetime import date

from .client import MarketoClient
from .config import Config
from .report import render_html
from .stats import MonthlyStats, gather


def _demo_stats(year: int, month: int) -> MonthlyStats:
    return MonthlyStats(
        year=year,
        month=month,
        new_contacts=1284,
        new_accounts=212,
        unsubscribes=47,
        marketable_contacts=18630,
        brochure_downloads=389,
        deals={"New Linac": 9, "New SGRT Purchase": 5},
        notes=["Demo data — not from a live Marketo instance."],
    )


def _parse_month(value: str) -> tuple[int, int]:
    try:
        y, m = value.split("-")
        y, m = int(y), int(m)
        if not 1 <= m <= 12:
            raise ValueError
        return y, m
    except ValueError:
        raise SystemExit(f"Invalid --month '{value}', expected YYYY-MM")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="marketo_stats")
    today = date.today()
    last_month = today.replace(day=1)
    last_month = (last_month.replace(year=last_month.year - 1, month=12)
                  if last_month.month == 1
                  else last_month.replace(month=last_month.month - 1))
    parser.add_argument(
        "--month",
        default=f"{last_month.year:04d}-{last_month.month:02d}",
        help="Month to report, YYYY-MM (default: previous month)",
    )
    parser.add_argument("--config", default="config.json", help="Path to config JSON")
    parser.add_argument(
        "-o", "--output", default="marketo_stats.html", help="Output HTML file"
    )
    parser.add_argument(
        "--demo", action="store_true", help="Render sample data without calling Marketo"
    )
    args = parser.parse_args(argv)

    year, month = _parse_month(args.month)

    if args.demo:
        stats = _demo_stats(year, month)
    else:
        cfg = Config.load(args.config)
        cfg.require_connection()
        client = MarketoClient(cfg.base_url, cfg.client_id, cfg.client_secret)
        stats = gather(client, cfg, year, month)

    with open(args.output, "w", encoding="utf-8") as fh:
        fh.write(render_html(stats))

    print(f"Wrote {args.output} for {stats.month_label}")
    print(
        f"  new_contacts={stats.new_contacts} new_accounts={stats.new_accounts} "
        f"unsubscribes={stats.unsubscribes} marketable={stats.marketable_contacts} "
        f"deals={stats.total_new_deals} brochure_downloads={stats.brochure_downloads}"
    )
    for note in stats.notes:
        print(f"  note: {note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
