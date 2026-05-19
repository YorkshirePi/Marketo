# Marketo Monthly Team Statistics

Generates a standalone HTML dashboard of key team metrics for a given month,
pulled from the Adobe Marketo REST API.

Metrics reported:

| Metric | Source in Marketo |
|---|---|
| New contacts | `New Lead` activity (type 12) |
| New accounts | distinct company across the month's new contacts |
| Unsubscribes | `Unsubscribe Email` activity (type 22) |
| New deals identified (New Linac, New SGRT purchase) | configurable activity types (`deal_definitions`) |
| Contacts we can market to | members of a configured list, excluding unsubscribed / suspended / invalid |
| Brochure downloads | `Fill Out Form` (type 2) for configured forms and/or `Click Link` (type 11) matching configured URL patterns |

No third-party dependencies — Python 3.9+ standard library only.

## The app (no terminal needed)

Double-click **`Marketo Stats.pyw`**. A window opens where you:

1. pick your `config.json` (or tick **Demo mode** to preview with no login),
2. set the **From** and **To / reference** month,
3. click one of the buttons:
   - **Custom range** — every month From → To, with a bar chart per measure.
   - **Last 12 months** — the 12 months ending at the reference month.
   - **YTD vs prior YTD** — Jan→reference month this year vs the same span
     last year, both periods drawn in different colours.
   - **Month vs same month last year** — the reference month vs that month a
     year earlier, in different colours.

Presets use the **To / reference** month as their anchor; only Custom range
uses the From month.

The report opens automatically in your browser and is saved next to your
config file. The filename always includes the period, e.g.
`marketo_stats_2025-09_to_2026-04.html` or `marketo_stats_2026-04.html`.

Requires Python 3.9+ from [python.org](https://www.python.org/downloads/)
(its installer includes Tkinter, which the app uses — nothing else to
install). On Windows, if double-click opens the file in an editor instead of
running it, right-click → *Open with* → *Python*.

Pick a single month and you get the card view; pick a range and you get a
trend report with a bar chart per measure plus a month-by-month table.

## Quick preview (no credentials)

```bash
python -m marketo_stats --demo --from 2025-09 --to 2026-04
```

Or just tick **Demo mode** in the app.

## Real run

1. Create a Marketo **Custom Service** (Admin → LaunchPoint) to get a
   `client_id` / `client_secret`, and note your REST endpoint base URL
   (Admin → Web Services), e.g. `https://123-ABC-456.mktorest.com`.
2. Copy and fill in the config:

   ```bash
   cp config.example.json config.json
   ```

   - `marketable_list_id`: id of the Marketo list/smart list representing your
     marketable database.
   - `brochure_form_ids`: form ids of gated brochure/datasheet forms.
   - `brochure_link_patterns`: URL fragments that indicate a brochure click
     (used when brochures are ungated links).
   - `deal_definitions`: map your "deal identified" signals to the Marketo
     activity type that records them. Use the optional `attribute`/`value`
     filter when one activity type covers several deal kinds. Find activity
     type ids via `GET /rest/v1/activities/types.json`.

   Secrets are best supplied via environment variables instead of the file:

   ```bash
   export MARKETO_BASE_URL=https://123-ABC-456.mktorest.com
   export MARKETO_CLIENT_ID=...
   export MARKETO_CLIENT_SECRET=...
   ```

3. Generate the report — use the app, or the terminal:

   ```bash
   python -m marketo_stats --month 2026-04                 # one month
   python -m marketo_stats --from 2025-09 --to 2026-04      # range, graphed
   python -m marketo_stats --last12 --month 2026-04         # trailing 12
   python -m marketo_stats --ytd-vs-prior --month 2026-04   # YTD vs prior YTD
   python -m marketo_stats --month-vs-prior-year --month 2026-04
   ```

   With no month given it defaults to the previous calendar month. The output
   filename includes the period automatically; override with `-o name.html`
   if you want.

## Notes

- Any metric whose configuration is missing is skipped and called out in a
  "Notes" section on the report rather than failing the whole run.
- "New accounts" is derived as the count of distinct companies among the
  month's new contacts, since Marketo company objects are not queryable by
  creation date over REST. Adjust `stats.py` if you sync accounts from CRM and
  prefer a different definition.
- The client handles OAuth token refresh, result paging, Marketo rate-limit
  back-off, and transient network retries.

## Monthly automation

Run it on a schedule (e.g. cron on the 1st) and publish the HTML wherever the
team reads it:

```cron
0 6 1 * * cd /path/to/Marketo && python -m marketo_stats -o /var/www/marketo/index.html
```

(For a rolling trend, e.g. the last 12 months, schedule
`python -m marketo_stats --from 2025-06 --to 2026-05`.)
