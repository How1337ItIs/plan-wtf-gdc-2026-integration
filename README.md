# GDC 2026 -> plan.wtf Local Integration Pack

Local, handoff-ready integration of GDC 2026 events for plan.wtf.

Public repository: `https://github.com/How1337ItIs/plan-wtf-gdc-2026-integration`

## What this repo now provides

- Cleaned, deduped canonical event feed generated from `source/gdc_2026_master_list.md`
- plan.wtf-normalized feed with stable IDs + ISO datetimes
- Postgres/Supabase seed SQL that can be run directly
- Drop-in frontend adapter module for loading/merging imported events
- Local mock page wired to the normalized feed

## File layout

```text
plan-wtf-gdc/
├── index.html                              # Local mock (Map/List/Table)
├── integrate.example.js                    # Drop-in JS adapter for plan.wtf
├── data/
│   ├── gdc_2026_events.json                # Canonical cleaned feed (301 events)
│   ├── gdc_2026_events.csv
│   ├── gdc_2026_venues_reference.json      # Venue frequency list (181 venues)
│   ├── planwtf_gdc_2026_events.json        # plan.wtf-normalized feed (301 events)
│   └── planwtf_gdc_2026_events.csv
├── sql/
│   ├── 001_planwtf_gdc_2026_seed.sql       # Direct DB seed/upsert script
│   └── 002_merge_into_events_template.sql  # Template merge into core events table
├── docs/
│   ├── PLAN_WTF_INTEGRATION_README.md      # Team handoff instructions
│   └── GDC_2026_COMPLETION_PLAN.md
└── source/
    ├── gdc_2026_master_list.md
    └── parse_gdc_to_planwtf.py             # Regenerates all artifacts above
```

## Quick start

```bash
python3 source/parse_gdc_to_planwtf.py
python3 -m http.server 8080
```

Open `http://localhost:8080`.

## Real team integration path

1. Run `sql/001_planwtf_gdc_2026_seed.sql` in Postgres/Supabase.
2. Adapt and run `sql/002_merge_into_events_template.sql` if you want records copied into your core `events` table.
3. Load events in app with helpers from `integrate.example.js`.
4. Use `data/planwtf_gdc_2026_events.json` as source of truth for frontend imports.

Detailed instructions: `docs/PLAN_WTF_INTEGRATION_README.md`.

## Handoff checklist

1. Confirm `python3 source/parse_gdc_to_planwtf.py` runs cleanly after any source edits.
2. Verify `data/planwtf_gdc_2026_events.json` event count matches SQL seed row count.
3. Import SQL seed into staging DB and validate event rendering.
4. Merge via adapter (`integrate.example.js`) or core-table template SQL.
