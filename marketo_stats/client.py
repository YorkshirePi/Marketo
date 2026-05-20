"""A small Marketo REST API client (standard library only).

Handles OAuth token caching/refresh, paging tokens, result paging, and the
two transient failure modes worth retrying: token expiry and rate limiting.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Iterator

# Marketo activity type ids are global constants, identical across instances.
ACTIVITY_NEW_LEAD = 12
ACTIVITY_FILL_OUT_FORM = 2
ACTIVITY_CLICK_LINK = 11
ACTIVITY_UNSUBSCRIBE_EMAIL = 22

# Marketo error codes that mean "retry after refreshing the token".
_TOKEN_ERRORS = {"601", "602"}
# Error codes that mean "you are being rate limited; back off".
_RATE_ERRORS = {"606", "615", "604"}

_MAX_NETWORK_RETRIES = 4


class MarketoError(RuntimeError):
    pass


class MarketoClient:
    def __init__(self, base_url: str, client_id: str, client_secret: str):
        self.base_url = base_url.rstrip("/")
        self._client_id = client_id
        self._client_secret = client_secret
        self._token: str | None = None
        self._token_expiry = 0.0
        self._activity_types: dict[str, int] | None = None

    # -- HTTP plumbing ----------------------------------------------------

    def _request(self, url: str) -> dict[str, Any]:
        last_err: Exception | None = None
        for attempt in range(_MAX_NETWORK_RETRIES):
            try:
                with urllib.request.urlopen(url, timeout=60) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                # 4xx/5xx with a JSON Marketo body still parse usefully.
                try:
                    return json.loads(exc.read().decode("utf-8"))
                except Exception:
                    last_err = exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_err = exc
            time.sleep(2 ** (attempt + 1))
        raise MarketoError(f"Network failure calling Marketo: {last_err}")

    def _access_token(self, force: bool = False) -> str:
        if not force and self._token and time.time() < self._token_expiry - 30:
            return self._token
        params = urllib.parse.urlencode(
            {
                "grant_type": "client_credentials",
                "client_id": self._client_id,
                "client_secret": self._client_secret,
            }
        )
        data = self._request(f"{self.base_url}/identity/oauth/token?{params}")
        if "access_token" not in data:
            raise MarketoError(f"Authentication failed: {data}")
        self._token = data["access_token"]
        self._token_expiry = time.time() + int(data.get("expires_in", 3600))
        return self._token

    def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """GET a REST endpoint, transparently handling token + rate limits."""
        for attempt in range(5):
            query = dict(params or {})
            query["access_token"] = self._access_token(force=attempt > 0 and self._last_token_error)
            url = f"{self.base_url}{path}?{urllib.parse.urlencode(query, doseq=True)}"
            data = self._request(url)
            if data.get("success", False):
                return data
            codes = {str(e.get("code")) for e in data.get("errors", [])}
            self._last_token_error = bool(codes & _TOKEN_ERRORS)
            if codes & _TOKEN_ERRORS:
                continue  # refresh token and retry
            if codes & _RATE_ERRORS:
                time.sleep(2 ** (attempt + 1) * 5)
                continue
            raise MarketoError(f"Marketo API error on {path}: {data.get('errors')}")
        raise MarketoError(f"Giving up on {path} after repeated Marketo errors")

    _last_token_error = False

    # -- High level helpers ----------------------------------------------

    def activity_types(self) -> dict[str, int]:
        """Map of activity type name -> id for this Marketo instance.

        Cached for the life of the client. Activity ids vary by instance
        (especially for custom activities), so always discover by name.
        """
        if self._activity_types is None:
            data = self.get("/rest/v1/activities/types.json")
            self._activity_types = {
                row["name"]: int(row["id"]) for row in data.get("result", [])
            }
        return self._activity_types

    def paging_token(self, since_datetime: str) -> str:
        data = self.get(
            "/rest/v1/activities/pagingtoken.json",
            {"sinceDatetime": since_datetime},
        )
        return data["nextPageToken"]

    def iter_activities(
        self,
        paging_token: str,
        activity_type_ids: list[int],
        list_id: int | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Yield activity records of the given types from the token forward.

        Marketo returns activities in ascending activityDate order; callers
        bound the end of the window themselves.
        """
        token = paging_token
        while True:
            params: dict[str, Any] = {
                "nextPageToken": token,
                "activityTypeIds": ",".join(str(i) for i in activity_type_ids),
            }
            if list_id is not None:
                params["listId"] = list_id
            data = self.get("/rest/v1/activities.json", params)
            for row in data.get("result", []):
                yield row
            token = data.get("nextPageToken", token)
            if not data.get("moreResult"):
                return

    def iter_list_members(
        self, list_id: int, fields: list[str]
    ) -> Iterator[dict[str, Any]]:
        token: str | None = None
        while True:
            params: dict[str, Any] = {
                "fields": ",".join(fields),
                "batchSize": 300,
            }
            if token:
                params["nextPageToken"] = token
            data = self.get(f"/rest/v1/list/{list_id}/leads.json", params)
            for row in data.get("result", []):
                yield row
            token = data.get("nextPageToken")
            if not data.get("moreResult") or not token:
                return

    def get_leads_by_ids(
        self, lead_ids: list[int], fields: list[str]
    ) -> Iterator[dict[str, Any]]:
        for i in range(0, len(lead_ids), 300):  # Marketo caps filterValues at 300
            chunk = lead_ids[i : i + 300]
            data = self.get(
                "/rest/v1/leads.json",
                {
                    "filterType": "id",
                    "filterValues": ",".join(str(x) for x in chunk),
                    "fields": ",".join(fields),
                },
            )
            yield from data.get("result", [])
