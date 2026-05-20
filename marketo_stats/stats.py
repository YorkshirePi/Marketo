"""Compute the monthly team statistics from Marketo."""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Iterator

from .client import MarketoClient, MarketoError
from .config import Config, DealDefinition

# Fallback ids if a Marketo instance does not return the standard activity
# types via the discovery endpoint. Real ids vary by instance, so we always
# prefer to look them up by name.
_STANDARD_ACTIVITY_NAMES = {
    "new_lead": "New Lead",
    "fill_form": "Fill Out Form",
    "click_link": "Click Link",
    "unsubscribe": "Unsubscribe Email",
}


def _resolve_activity_ids(
    client: MarketoClient, notes: list[str]
) -> dict[str, int | None]:
    try:
        types = client.activity_types()
    except MarketoError as exc:
        notes.append(f"Could not list activity types: {exc}")
        return {k: None for k in _STANDARD_ACTIVITY_NAMES}
    out: dict[str, int | None] = {}
    for key, name in _STANDARD_ACTIVITY_NAMES.items():
        out[key] = types.get(name)
        if out[key] is None:
            notes.append(
                f"Activity '{name}' not found in this Marketo instance; "
                f"that metric will be 0."
            )
    return out


def _resolve_deal_ids(
    client: MarketoClient,
    deals: list[DealDefinition],
    notes: list[str],
) -> list[tuple[DealDefinition, int]]:
    try:
        types = client.activity_types()
    except MarketoError:
        types = {}
    resolved: list[tuple[DealDefinition, int]] = []
    for d in deals:
        aid = d.activity_type_id
        if not aid and d.activity_name:
            aid = types.get(d.activity_name)
        if not aid:
            notes.append(
                f"Deal '{d.name}' has no resolvable Marketo activity "
                f"(set activity_name or activity_type_id in config)."
            )
            continue
        resolved.append((d, aid))
    return resolved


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

    ids = _resolve_activity_ids(client, stats.notes)
    deals = _resolve_deal_ids(client, cfg.deal_definitions, stats.notes)

    wanted_types = sorted(
        {v for v in ids.values() if v is not None} | {aid for _, aid in deals}
    )

    new_lead_ids: list[int] = []
    deal_counts: dict[str, int] = {d.name: 0 for d in cfg.deal_definitions}

    try:
        token = client.paging_token(start)
        for i in range(0, len(wanted_types), 10):
            chunk = wanted_types[i : i + 10]
            for row in client.iter_activities(token, chunk):
                adate = _activity_date(row)
                if adate and adate > end_dt:
                    break
                tid = row.get("activityTypeId")
                if tid == ids["new_lead"]:
                    stats.new_contacts += 1
                    if row.get("leadId"):
                        new_lead_ids.append(int(row["leadId"]))
                elif tid == ids["unsubscribe"]:
                    stats.unsubscribes += 1
                elif tid == ids["fill_form"]:
                    form_id = (
                        row.get("primaryAttributeValueId")
                        or int(_attr(row, "Form Name") or 0)
                    )
                    if form_id in cfg.brochure_form_ids:
                        stats.brochure_downloads += 1
                elif tid == ids["click_link"]:
                    link = (_attr(row, "Webpage URL") or "") + (
                        _attr(row, "Link") or ""
                    )
                    if any(p.lower() in link.lower() for p in cfg.brochure_link_patterns):
                        stats.brochure_downloads += 1
                for d, aid in deals:
                    if tid != aid:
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
            scanned = 0
            rej_unsub = rej_susp = rej_invalid = 0
            count = 0
            for lead in client.iter_list_members(
                cfg.marketable_list_id,
                ["unsubscribed", "marketingSuspended", "emailInvalid"],
            ):
                scanned += 1
                if lead.get("unsubscribed"):
                    rej_unsub += 1
                elif lead.get("marketingSuspended"):
                    rej_susp += 1
                elif lead.get("emailInvalid"):
                    rej_invalid += 1
                else:
                    count += 1
            stats.marketable_contacts = count
            if scanned == 0:
                stats.notes.append(
                    f"Marketable list id {cfg.marketable_list_id} returned no "
                    "members — check the list exists and the API user can see it."
                )
            else:
                stats.notes.append(
                    f"Marketable: scanned {scanned:,} list members "
                    f"(excluded {rej_unsub:,} unsubscribed, "
                    f"{rej_susp:,} suspended, {rej_invalid:,} invalid)."
                )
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
