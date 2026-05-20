"""Configuration loading.

Org-specific identifiers (list ids, form ids, deal activity types) live in a
JSON config file so the same code works across Marketo instances. Secrets can
be supplied via the file or, preferably, environment variables.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any


@dataclass
class DealDefinition:
    """A "deal identified" signal, expressed as a Marketo activity.

    name: label shown on the report (e.g. "New Linac").
    activity_name: human-readable Marketo activity type to match by name —
        recommended, since ids vary by instance (e.g. "New Linac Notification").
    activity_type_id: numeric activity type id (optional; only needed if you
        do not know the activity name).
    attribute / value: optional primary-attribute filter on each activity
        (e.g. attribute "Product Line", value "SGRT") for cases where a
        single activity type covers several deal kinds.
    """

    name: str
    activity_name: str | None = None
    activity_type_id: int | None = None
    attribute: str | None = None
    value: str | None = None

    @staticmethod
    def from_dict(d: dict[str, Any]) -> "DealDefinition":
        aid = d.get("activity_type_id")
        return DealDefinition(
            name=d["name"],
            activity_name=d.get("activity_name"),
            activity_type_id=int(aid) if aid not in (None, "") else None,
            attribute=d.get("attribute"),
            value=d.get("value"),
        )


@dataclass
class Config:
    # Connection
    base_url: str = ""  # e.g. https://123-ABC-456.mktorest.com
    client_id: str = ""
    client_secret: str = ""

    # Metric sources (all org-specific)
    marketable_list_id: int | None = None
    brochure_form_ids: list[int] = field(default_factory=list)
    brochure_link_patterns: list[str] = field(default_factory=list)
    deal_definitions: list[DealDefinition] = field(default_factory=list)

    # ISO 8601 offset used when talking to Marketo, e.g. "+00:00".
    utc_offset: str = "+00:00"

    @staticmethod
    def load(path: str | None) -> "Config":
        data: dict[str, Any] = {}
        if path and os.path.exists(path):
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)

        cfg = Config(
            base_url=os.environ.get("MARKETO_BASE_URL", data.get("base_url", "")),
            client_id=os.environ.get("MARKETO_CLIENT_ID", data.get("client_id", "")),
            client_secret=os.environ.get(
                "MARKETO_CLIENT_SECRET", data.get("client_secret", "")
            ),
            marketable_list_id=data.get("marketable_list_id"),
            brochure_form_ids=[int(x) for x in data.get("brochure_form_ids", [])],
            brochure_link_patterns=list(data.get("brochure_link_patterns", [])),
            deal_definitions=[
                DealDefinition.from_dict(x) for x in data.get("deal_definitions", [])
            ],
            utc_offset=data.get("utc_offset", "+00:00"),
        )
        return cfg

    def require_connection(self) -> None:
        missing = [
            name
            for name, val in (
                ("base_url", self.base_url),
                ("client_id", self.client_id),
                ("client_secret", self.client_secret),
            )
            if not val
        ]
        if missing:
            raise SystemExit(
                "Missing Marketo connection settings: "
                + ", ".join(missing)
                + ".\nSet them in the config file or via MARKETO_BASE_URL / "
                "MARKETO_CLIENT_ID / MARKETO_CLIENT_SECRET."
            )
