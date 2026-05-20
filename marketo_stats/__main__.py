"""Command line entry point.

  python -m marketo_stats --month 2026-04
  python -m marketo_stats --from 2026-01 --to 2026-06
  python -m marketo_stats --last12
  python -m marketo_stats --ytd-vs-prior
  python -m marketo_stats --month-vs-prior-year --month 2026-04
  python -m marketo_stats --demo --ytd-vs-prior

Prefer the graphical app if you don't want to use a terminal:
  double-click "Marketo Stats.pyw"  (or: python -m marketo_stats.gui)
"""

from __future__ import annotations

import argparse
import sys
from datetime import date

from .client import MarketoClient
from .config import Config
from .periods import (
    Plan,
    plan_last12,
    plan_month_vs_prior_year,
    plan_range,
    plan_ytd_vs_prior,
)
from .report import build_html
from .stats import MonthlyStats, gather


def demo_stats(year: int, month: int) -> MonthlyStats:
    """Deterministic sample data so previews (incl. year-on-year) vary."""
    s = year * 12 + month
    return MonthlyStats(
        year=year,
        month=month,
        new_contacts=950 + (s % 30) * 22 + (month * 9),
        new_accounts=150 + (s % 18) * 4 + (month % 4),
        unsubscribes=35 + (s * 3) % 26,
        marketable_contacts=15000 + (s % 48) * 95,
        brochure_downloads=240 + (s * 17) % 180,
        deals={
            "New Linac": 4 + (s % 7),
            "New SGRT Purchase": 2 + (s * 2) % 6,
        },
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
        raise SystemExit(f"Invalid month '{value}', expected YYYY-MM")


def _prev_month() -> tuple[int, int]:
    pm = date.today().replace(day=1)
    pm = pm.replace(year=pm.year - 1, month=12) if pm.month == 1 else pm.replace(
        month=pm.month - 1
    )
    return pm.year, pm.month


def build_stats_map(
    plan: Plan, demo: bool, cfg_path: str, progress=print
) -> dict[tuple[int, int], MonthlyStats]:
    """Fetch (or fake) every month the plan needs, once."""
    if demo:
        return {(y, m): demo_stats(y, m) for (y, m) in plan.months}
    cfg = Config.load(cfg_path)
    cfg.require_connection()
    client = MarketoClient(cfg.base_url, cfg.client_id, cfg.client_secret)
    out: dict[tuple[int, int], MonthlyStats] = {}
    total = len(plan.months)
    for i, (y, m) in enumerate(plan.months, 1):
        progress(f"[{i}/{total}] Fetching {y}-{m:02d}…")
        out[(y, m)] = gather(client, cfg, y, m)
    return out


def _demo_series(months):  # kept for backwards compatibility
    return [demo_stats(y, m) for y, m in months]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="marketo_stats")
    parser.add_argument("--month", help="Single month, YYYY-MM")
    parser.add_argument("--from", dest="start", help="Range start month, YYYY-MM")
    parser.add_argument("--to", dest="end", help="Range end month, YYYY-MM")
    parser.add_argument("--last12", action="store_true", help="Trailing 12 months")
    parser.add_argument(
        "--ytd-vs-prior", action="store_true", help="YTD vs prior-year YTD"
    )
    parser.add_argument(
        "--month-vs-prior-year",
        action="store_true",
        help="A month vs the same month last year",
    )
    parser.add_argument("--config", default="config.json", help="Path to config JSON")
    parser.add_argument("-o", "--output", help="Output HTML file")
    parser.add_argument(
        "--demo", action="store_true", help="Render sample data without calling Marketo"
    )
    parser.add_argument(
        "--list-activities",
        action="store_true",
        help="Print every activity type in your Marketo instance and exit "
        "(useful for finding the right name for deal_definitions)",
    )
    args = parser.parse_args(argv)

    if args.list_activities:
        cfg = Config.load(args.config)
        cfg.require_connection()
        client = MarketoClient(cfg.base_url, cfg.client_id, cfg.client_secret)
        for name, aid in sorted(client.activity_types().items()):
            print(f"  {aid:>6}  {name}")
        return 0

    anchor = _parse_month(args.month) if args.month else _prev_month()

    if args.last12:
        plan = plan_last12(*anchor)
    elif args.ytd_vs_prior:
        plan = plan_ytd_vs_prior(*anchor)
    elif args.month_vs_prior_year:
        plan = plan_month_vs_prior_year(*anchor)
    elif args.start or args.end:
        sy, sm = _parse_month(args.start or args.end)
        ey, em = _parse_month(args.end or args.start)
        plan = plan_range(sy, sm, ey, em)
    else:
        plan = plan_range(anchor[0], anchor[1], anchor[0], anchor[1])

    stats_map = build_stats_map(plan, args.demo, args.config)
    output = args.output or f"{plan.name}.html"
    with open(output, "w", encoding="utf-8") as fh:
        fh.write(build_html(plan, stats_map))

    print(f"Wrote {output}")
    for (y, m) in plan.months:
        s = stats_map[(y, m)]
        print(
            f"  {s.month_label}: new_contacts={s.new_contacts} "
            f"new_accounts={s.new_accounts} unsubscribes={s.unsubscribes} "
            f"marketable={s.marketable_contacts} deals={s.total_new_deals} "
            f"brochure_downloads={s.brochure_downloads}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
