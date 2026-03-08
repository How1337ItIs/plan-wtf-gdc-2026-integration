/**
 * plan.wtf drop-in helpers for importing GDC 2026 events.
 *
 * Primary feed (normalized): ./data/planwtf_gdc_2026_events.json
 * Canonical feed (legacy shape): ./data/gdc_2026_events.json
 */

const DEFAULT_PLANWTF_DATA_URL = './data/planwtf_gdc_2026_events.json';

function normalizePlanWtfEvent(rawEvent) {
  const title = rawEvent.title || rawEvent.name || '';
  const slug = rawEvent.slug || title.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/(^-|-$)/g, '');
  const externalId = rawEvent.external_id || `${rawEvent.source || 'gdc_2026'}:${rawEvent.start_date || rawEvent.date || 'unknown'}:${slug}:${rawEvent.start_time || 'na'}`;

  return {
    id: rawEvent.id || externalId.replace(/:/g, '-'),
    external_id: externalId,
    source: rawEvent.source || 'gdc_2026',
    conference: rawEvent.conference || 'GDC 2026',
    title,
    slug,
    start_date: rawEvent.start_date || rawEvent.date || null,
    end_date: rawEvent.end_date || rawEvent.start_date || rawEvent.date || null,
    start_time: rawEvent.start_time || null,
    end_time: rawEvent.end_time || null,
    time_display: rawEvent.time_display || null,
    start_at: rawEvent.start_at || null,
    end_at: rawEvent.end_at || null,
    all_day: Boolean(rawEvent.all_day),
    timezone: rawEvent.timezone || 'America/Los_Angeles',
    venue: rawEvent.venue || rawEvent.location_text || rawEvent.location || null,
    location_text: rawEvent.location_text || rawEvent.venue || rawEvent.location || null,
    city: rawEvent.city || 'San Francisco',
    region: rawEvent.region || 'CA',
    country: rawEvent.country || 'US',
    url: rawEvent.url || null,
    price_text: rawEvent.price_text || rawEvent.price || null,
    is_free: typeof rawEvent.is_free === 'boolean' ? rawEvent.is_free : null,
    notes: rawEvent.notes || null,
    tags: Array.isArray(rawEvent.tags) ? rawEvent.tags : [],
    compiled: rawEvent.compiled || null,
  };
}

function toPlanWtfUiShape(normalizedEvent) {
  return {
    id: normalizedEvent.id,
    sourceId: normalizedEvent.external_id,
    source: normalizedEvent.source,
    title: normalizedEvent.title,
    startsAt: normalizedEvent.start_at,
    endsAt: normalizedEvent.end_at,
    timezone: normalizedEvent.timezone,
    date: normalizedEvent.start_date,
    startTime: normalizedEvent.start_time,
    endTime: normalizedEvent.end_time,
    timeDisplay: normalizedEvent.time_display,
    venue: normalizedEvent.venue,
    location: normalizedEvent.location_text,
    city: normalizedEvent.city,
    region: normalizedEvent.region,
    country: normalizedEvent.country,
    url: normalizedEvent.url,
    price: normalizedEvent.price_text,
    isFree: normalizedEvent.is_free,
    notes: normalizedEvent.notes,
    tags: normalizedEvent.tags,
    conference: normalizedEvent.conference,
  };
}

function mergeImportedEvents(existingEvents, importedEvents) {
  const merged = new Map();

  existingEvents.forEach((event) => {
    const key = event.external_id || event.sourceId || event.id;
    if (key) {
      merged.set(key, event);
    }
  });

  importedEvents.forEach((event) => {
    const key = event.external_id || event.sourceId || event.id;
    if (key) {
      merged.set(key, event);
    }
  });

  return Array.from(merged.values());
}

async function loadGdc2026PlanWtfBundle(dataUrl = DEFAULT_PLANWTF_DATA_URL) {
  const response = await fetch(dataUrl);
  if (!response.ok) {
    throw new Error(`Failed to load ${dataUrl}: ${response.status}`);
  }

  const payload = await response.json();
  const normalizedEvents = (payload.events || []).map(normalizePlanWtfEvent);
  const uiEvents = normalizedEvents.map(toPlanWtfUiShape);

  return {
    conference: payload.conference || 'GDC 2026',
    conference_dates: payload.conference_dates || '2026-03-09 to 2026-03-13',
    venue: payload.venue || 'Moscone Center, San Francisco',
    source: payload.source || 'gdc_2026',
    timezone: payload.timezone || 'America/Los_Angeles',
    compiled: payload.compiled || null,
    event_count: normalizedEvents.length,
    events: normalizedEvents,
    ui_events: uiEvents,
  };
}

/**
 * Backward-compatible loader for the old local mock shape.
 */
async function loadGdc2026EventsLegacy(dataUrl = DEFAULT_PLANWTF_DATA_URL) {
  const bundle = await loadGdc2026PlanWtfBundle(dataUrl);

  return {
    conference: bundle.conference,
    conference_dates: bundle.conference_dates,
    venue: bundle.venue,
    compiled: bundle.compiled,
    event_count: bundle.event_count,
    events: bundle.events.map((event) => ({
      name: event.title,
      date: event.start_date,
      start_time: event.start_time,
      end_time: event.end_time,
      time_display: event.time_display,
      location: event.location_text || event.venue || '',
      url: event.url || '',
      price: event.price_text || '',
      notes: event.notes || '',
    })),
  };
}

export {
  DEFAULT_PLANWTF_DATA_URL,
  loadGdc2026PlanWtfBundle,
  loadGdc2026EventsLegacy,
  mergeImportedEvents,
  normalizePlanWtfEvent,
  toPlanWtfUiShape,
};
