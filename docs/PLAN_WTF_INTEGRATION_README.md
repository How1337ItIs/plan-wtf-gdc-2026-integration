# plan.wtf Integration Handoff (GDC 2026)

This repo is now set up so the production team can import GDC 2026 events with minimal glue code.

Published source repo: `https://github.com/How1337ItIs/plan-wtf-gdc-2026-integration`

## Generated artifacts

- `data/planwtf_gdc_2026_events.json`
  - Normalized app feed (stable IDs, ISO timestamps, timezone, tags)
  - Event count: **301**
- `data/planwtf_gdc_2026_events.csv`
  - Same normalized dataset in CSV form
- `data/gdc_2026_events.json`
  - Canonical cleaned source feed in legacy/simple shape
- `data/gdc_2026_venues_reference.json`
  - Venue list + event counts (for map geocoding/indexing)
- `sql/001_planwtf_gdc_2026_seed.sql`
  - Creates/upserts `public.planwtf_external_events`
- `sql/002_merge_into_events_template.sql`
  - Template SQL for copying staged rows into your core `events` table

## Recommended import flow

1. Regenerate artifacts (if source markdown changed):

```bash
python3 source/parse_gdc_to_planwtf.py
```

2. Seed DB:

- Run `sql/001_planwtf_gdc_2026_seed.sql` in your Postgres/Supabase environment.
- This creates `public.planwtf_external_events` and upserts all GDC events by `external_id`.

3. Optional core-table merge:

- Adapt `sql/002_merge_into_events_template.sql` to your exact `events` schema.
- Run it after seeding if your app reads only from the core table.

4. Wire frontend import:

- Use `integrate.example.js` helpers.
- Preferred loader: `loadGdc2026PlanWtfBundle()`.
- Merge helper: `mergeImportedEvents(existingEvents, importedEvents)`.

## Release checklist for the real team

1. Re-run generator: `python3 source/parse_gdc_to_planwtf.py`.
2. Confirm `event_count` in `data/planwtf_gdc_2026_events.json` matches SQL seed row count.
3. Apply `sql/001_planwtf_gdc_2026_seed.sql` in staging.
4. Validate map/list/table rendering against imported rows.
5. Apply production import and (optional) core-table merge.

## Normalized event shape

`data/planwtf_gdc_2026_events.json` -> `events[]` item fields:

- `id`
- `external_id`
- `source`
- `conference`
- `title`
- `slug`
- `start_date`
- `end_date`
- `start_time`
- `end_time`
- `time_display`
- `start_at`
- `end_at`
- `all_day`
- `timezone`
- `venue`
- `location_text`
- `city`
- `region`
- `country`
- `url`
- `price_text`
- `is_free`
- `notes`
- `tags`
- `compiled`

## Table created by seed SQL

`public.planwtf_external_events` stores normalized imported rows with:

- `external_id` (PK)
- event timing/location fields
- `tags` (`jsonb`)
- `raw_event` (`jsonb`)
- `compiled`, `imported_at`, `updated_at`

This keeps third-party/event-pack data isolated from core `events` until you decide to merge.

## Optional: merge into existing core table

If you want to materialize into your own `events` table, run a mapping insert from `public.planwtf_external_events` using your internal schema. Keep `external_id` as the dedupe key.

## Local verification

```bash
python3 -m http.server 8080
```

Open `http://localhost:8080`. The mock page now prefers `data/planwtf_gdc_2026_events.json` and falls back to canonical JSON if needed.

## Notes on data quality fixes included

- Deduped overlapping rows between multi-day and day-by-day sections.
- Stripped markdown artifacts from names/times/locations.
- Fixed malformed multi-day row parsing (extra columns in source table).
- Expanded date ranges correctly for anchor/multi-day rows.
- Normalized time parsing and generated timezone-aware `start_at` / `end_at`.
