-- TEMPLATE ONLY
-- Merge imported GDC records into your core app events table.
-- Update table/column names to match your schema before running.

-- Assumed target columns (example):
-- public.events(
--   source,
--   source_id,
--   title,
--   starts_at,
--   ends_at,
--   timezone,
--   venue,
--   location_text,
--   city,
--   region,
--   country,
--   url,
--   price_text,
--   is_free,
--   notes,
--   tags,
--   metadata,
--   created_at,
--   updated_at
-- )

INSERT INTO public.events (
  source,
  source_id,
  title,
  starts_at,
  ends_at,
  timezone,
  venue,
  location_text,
  city,
  region,
  country,
  url,
  price_text,
  is_free,
  notes,
  tags,
  metadata,
  created_at,
  updated_at
)
SELECT
  ext.source,
  ext.external_id,
  ext.title,
  ext.start_at,
  ext.end_at,
  ext.timezone,
  ext.venue,
  ext.location_text,
  ext.city,
  ext.region,
  ext.country,
  ext.url,
  ext.price_text,
  ext.is_free,
  ext.notes,
  ext.tags,
  jsonb_build_object(
    'conference', ext.conference,
    'compiled', ext.compiled,
    'raw_event', ext.raw_event
  ) AS metadata,
  now() AS created_at,
  now() AS updated_at
FROM public.planwtf_external_events ext
WHERE ext.source = 'gdc_2026'
ON CONFLICT (source, source_id)
DO UPDATE SET
  title = EXCLUDED.title,
  starts_at = EXCLUDED.starts_at,
  ends_at = EXCLUDED.ends_at,
  timezone = EXCLUDED.timezone,
  venue = EXCLUDED.venue,
  location_text = EXCLUDED.location_text,
  city = EXCLUDED.city,
  region = EXCLUDED.region,
  country = EXCLUDED.country,
  url = EXCLUDED.url,
  price_text = EXCLUDED.price_text,
  is_free = EXCLUDED.is_free,
  notes = EXCLUDED.notes,
  tags = EXCLUDED.tags,
  metadata = EXCLUDED.metadata,
  updated_at = now();
