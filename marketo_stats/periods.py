"""Pure date logic for the report presets (no Marketo calls here).

A Plan describes *what* to fetch and *how* to present it, so the GUI/CLI and
the demo path can all share one code route.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass


@dataclass
class Plan:
    name: str  # used for the output filename
    title: str  # human-readable period shown on the report
    kind: str  # "trend" or "compare"
    months: list[tuple[int, int]]  # every (year, month) that must be fetched
    trend_months: list[tuple[int, int]] | None = None
    cat_labels: list[str] | None = None  # x-axis labels for compare
    a_label: str | None = None
    b_label: str | None = None
    a_months: list[tuple[int, int]] | None = None
    b_months: list[tuple[int, int]] | None = None


def _tag(y: int, m: int) -> str:
    return f"{y:04d}-{m:02d}"


def _add_months(y: int, m: int, delta: int) -> tuple[int, int]:
    idx = (y * 12 + (m - 1)) + delta
    return idx // 12, idx % 12 + 1


def _span(sy: int, sm: int, ey: int, em: int) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    y, m = sy, sm
    while (y, m) <= (ey, em):
        out.append((y, m))
        y, m = _add_months(y, m, 1)
    return out


def _trend_with_overlay(name: str, a: list[tuple[int, int]]) -> Plan:
    """Trend over months `a`, overlaying the same months a year earlier."""
    b = [(y - 1, m) for (y, m) in a]
    cats = [f"{calendar.month_abbr[m]} {str(y)[2:]}" for (y, m) in a]
    return Plan(
        name=name,
        title=(
            f"{calendar.month_name[a[0][1]]} {a[0][0]} – "
            f"{calendar.month_name[a[-1][1]]} {a[-1][0]} "
            f"(with prior year)"
        ),
        kind="compare",
        months=b + a,
        cat_labels=cats,
        a_label="Selected period",
        b_label="Previous year",
        a_months=a,
        b_months=b,
    )


def plan_range(sy: int, sm: int, ey: int, em: int) -> Plan:
    if (sy, sm) > (ey, em):
        raise SystemExit("Start month must not be after end month.")
    months = _span(sy, sm, ey, em)
    if len(months) == 1:
        # single-month range keeps the simple card view
        return Plan(
            name=f"marketo_stats_{_tag(sy, sm)}",
            title="",
            kind="trend",
            months=months,
            trend_months=months,
        )
    return _trend_with_overlay(
        f"marketo_stats_{_tag(sy, sm)}_to_{_tag(ey, em)}", months
    )


def plan_last12(anchor_y: int, anchor_m: int) -> Plan:
    sy, sm = _add_months(anchor_y, anchor_m, -11)
    months = _span(sy, sm, anchor_y, anchor_m)
    return _trend_with_overlay(
        f"marketo_stats_last12_{_tag(anchor_y, anchor_m)}", months
    )


def plan_ytd_vs_prior(anchor_y: int, anchor_m: int) -> Plan:
    a = _span(anchor_y, 1, anchor_y, anchor_m)
    b = _span(anchor_y - 1, 1, anchor_y - 1, anchor_m)
    cats = [calendar.month_abbr[m] for _, m in a]
    return Plan(
        name=f"marketo_stats_ytd_{anchor_y}_vs_{anchor_y - 1}",
        title=(
            f"Year to date {anchor_y} vs {anchor_y - 1} "
            f"(Jan–{calendar.month_abbr[anchor_m]})"
        ),
        kind="compare",
        months=b + a,
        cat_labels=cats,
        a_label=f"{anchor_y} YTD",
        b_label=f"{anchor_y - 1} YTD",
        a_months=a,
        b_months=b,
    )


def plan_month_vs_prior_year(y: int, m: int) -> Plan:
    return Plan(
        name=f"marketo_stats_{_tag(y, m)}_vs_{_tag(y - 1, m)}",
        title=(
            f"{calendar.month_name[m]} {y} vs {calendar.month_name[m]} {y - 1}"
        ),
        kind="compare",
        months=[(y - 1, m), (y, m)],
        cat_labels=[f"{calendar.month_abbr[m]}"],
        a_label=f"{calendar.month_abbr[m]} {y}",
        b_label=f"{calendar.month_abbr[m]} {y - 1}",
        a_months=[(y, m)],
        b_months=[(y - 1, m)],
    )
