"""Compute the monthly team statistics from Marketo."""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Iterator

from .client import (
    ACTIVITY_CLICK_LINK,
    ACTIVITY_FILL_OUT_FORM,
    ACTIVITY_NEW_LEAD,
    ACTIVITY_UNSUBSCRIBE_EMAIL,
    MarketoClient,
    MarketoError,
)
from .config import Config


@dataclass
class MonthlyStats:
    year: int
    month: int
    new_contacts: int = 0
    new_accounts: int = 0
    unsubscribes: int = 0
    deals: dict[str, int] = field(default_factory=dict)
    marketable_contacts: int = 0
    brochure_downloads: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def month_label(self) -> str:
        return f"{calendar.month_name[self.month]} {self.year}"

    @property
    def total_new_deals(self) -> int:
        return sum(self.deals.values())


def month_range(
    start_year: int, start_month: int, end_year: int, end_month: int
) -> Iterator[tuple[int, int]]:
    """Yield (year, month) inclusive from start to end."""
    if (start_year, start_month) > (end_year, end_month):
        raise SystemExit("Start month must not be after end month.")
    y, m = start_year, start_month
    while (y, m) <= (end_year, end_month):
        yield y, m
        m += 1
        if m == 13:
            m, y = 1, y + 1


def gather_range(
    client: MarketoClient,
    cfg: Config,
    start_year: int,
    start_month: int,
    end_year: int,
    end_month: int,
    progress: Callable[[str], None] | None = None,
) -> list["MonthlyStats"]:
    """Gather one MonthlyStats per month across an inclusive range."""
    results: list[MonthlyStats] = []
    months = list(month_range(start_year, start_month, end_year, end_month))
    for i, (y, m) in enumerate(months, 1):
        if progress:
            progress(f"[{i}/{len(months)}] Fetching {calendar.month_name[m]} {y}…")
        results.append(gather(client, cfg, y, m))
    return results


def _window(year: int, month: int, offset: str) -> tuple[str, str, datetime]:
    last_day = calendar.monthrange(year, month)[1]
    start = f"{year:04d}-{month:02d}-01T00:00:00{offset}"
    end = f"{year:04d}-{month:02d}-{last_day:02d}T23:59:59{offset}"
    end_dt = datetime.strptime(
        f"{year:04d}-{month:02d}-{last_day:02d}T23:59:59", "%Y-%m-%dT%H:%M:%S"
    )
    return start, end, end_dt


def _activity_date(row: dict) -> datetime | None:
    raw = row.get("activityDate")
    if not raw:
        return None
    # e.g. 2024-03-04T11:22:33Z or with offset
    txt = raw.replace("Z", "+0000")
    for fmt in ("%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%dT%H:%M:%S.%f%z"):
        try:
            return datetime.strptime(txt, fmt).replace(tzinfo=None)
        except ValueError:
            continue
    return None


def _attr(row: dict, name: str) -> str | None:
    for a in row.get("attributes", []) or []:
        if a.get("name") == name:
            return a.get("value")
    return None


def gather(client: MarketoClient, cfg: Config, year: int, month: int) -> MonthlyStats:
    stats = MonthlyStats(year=year, month=month)
    start, _end, end_dt = _window(year, month, cfg.utc_offset)

    deal_type_ids = sorted({d.activity_type_id for d in cfg.deal_definitions})
    # One activity sweep covers contacts, unsubscribes, forms, links, deals.
    wanted_types = sorted(
        {
            ACTIVITY_NEW_LEAD,
            ACTIVITY_UNSUBSCRIBE_EMAIL,
            ACTIVITY_FILL_OUT_FORM,
            ACTIVITY_CLICK_LINK,
            *deal_type_ids,
        }
    )

    new_lead_ids: list[int] = []
    deal_counts: dict[str, int] = {d.name: 0 for d in cfg.deal_definitions}

    try:
        token = client.paging_token(start)
        # activityTypeIds is capped at 10 per request; chunk if needed.
        for i in range(0, len(wanted_types), 10):
            chunk = wanted_types[i : i + 10]
            for row in client.iter_activities(token, chunk):
                adate = _activity_date(row)
                if adate and adate > end_dt:
                    break  # ascending order -> past the window
                tid = row.get("activityTypeId")
                if tid == ACTIVITY_NEW_LEAD:
                    stats.new_contacts += 1
                    if row.get("leadId"):
                        new_lead_ids.append(int(row["leadId"]))
                elif tid == ACTIVITY_UNSUBSCRIBE_EMAIL:
                    stats.unsubscribes += 1
                elif tid == ACTIVITY_FILL_OUT_FORM:
                    if int(_attr(row, "Form Name") or 0) in cfg.brochure_form_ids or (
                        row.get("primaryAttributeValueId") in cfg.brochure_form_ids
                    ):
                        stats.brochure_downloads += 1
                elif tid == ACTIVITY_CLICK_LINK:
                    link = (_attr(row, "Webpage URL") or "") + (
                        _attr(row, "Link") or ""
                    )
                    if any(p.lower() in link.lower() for p in cfg.brochure_link_patterns):
                        stats.brochure_downloads += 1
                for d in cfg.deal_definitions:
                    if tid != d.activity_type_id:
                        continue
                    if d.attribute and _attr(row, d.attribute) != d.value:
                        continue
                    deal_counts[d.name] += 1
    except MarketoError as exc:
        stats.notes.append(f"Activity metrics unavailable: {exc}")

    stats.deals = deal_counts

    # New accounts: distinct company among the month's new contacts.
    if new_lead_ids:
        try:
            companies: set[str] = set()
            for lead in client.get_leads_by_ids(new_lead_ids, ["company"]):
                c = (lead.get("company") or "").strip().lower()
                if c:
                    companies.add(c)
            stats.new_accounts = len(companies)
        except MarketoError as exc:
            stats.notes.append(f"New accounts unavailable: {exc}")

    # Marketable contacts: size of the configured marketable database list,
    # excluding any leads that are unsubscribed / suspended / invalid.
    if cfg.marketable_list_id is not None:
        try:
            count = 0
            for lead in client.iter_list_members(
                cfg.marketable_list_id,
                ["unsubscribed", "marketingSuspended", "emailInvalid"],
            ):
                if (
                    not lead.get("unsubscribed")
                    and not lead.get("marketingSuspended")
                    and not lead.get("emailInvalid")
                ):
                    count += 1
            stats.marketable_contacts = count
        except MarketoError as exc:
            stats.notes.append(f"Marketable contacts unavailable: {exc}")
    else:
        stats.notes.append(
            "Marketable contacts skipped: set 'marketable_list_id' in config."
        )

    if not cfg.brochure_form_ids and not cfg.brochure_link_patterns:
        stats.notes.append(
            "Brochure downloads skipped: configure 'brochure_form_ids' "
            "and/or 'brochure_link_patterns'."
        )
    if not cfg.deal_definitions:
        stats.notes.append(
            "New deals skipped: configure 'deal_definitions' "
            "(e.g. New Linac, New SGRT Purchase)."
        )

    return stats
