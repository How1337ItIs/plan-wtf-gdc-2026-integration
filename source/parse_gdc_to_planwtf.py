#!/usr/bin/env python3
"""
Build GDC 2026 data artifacts for local plan.wtf integration.

Outputs:
- data/gdc_2026_events.json
- data/gdc_2026_events.csv
- data/gdc_2026_venues_reference.json
- data/planwtf_gdc_2026_events.json
- data/planwtf_gdc_2026_events.csv
- sql/001_planwtf_gdc_2026_seed.sql
"""

from __future__ import annotations

import csv
import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable
from zoneinfo import ZoneInfo

CONFERENCE = "GDC 2026"
CONFERENCE_DATE_RANGE = "2026-03-09 to 2026-03-13"
VENUE = "Moscone Center, San Francisco"
TIMEZONE = "America/Los_Angeles"
SOURCE_ID = "gdc_2026"

CONFERENCE_START = date(2026, 3, 9)
CONFERENCE_END = date(2026, 3, 13)

SECTION_DATES = {
    "Saturday, March 7": date(2026, 3, 7),
    "Sunday, March 8": date(2026, 3, 8),
    "Monday, March 9": date(2026, 3, 9),
    "Tuesday, March 10": date(2026, 3, 10),
    "Wednesday, March 11": date(2026, 3, 11),
    "Thursday, March 12": date(2026, 3, 12),
    "Friday, March 13": date(2026, 3, 13),
    "Saturday, March 14": date(2026, 3, 14),
}

WEEKDAY_ORDER = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
WEEKDAY_TO_DATE = {
    "Mon": date(2026, 3, 9),
    "Tue": date(2026, 3, 10),
    "Wed": date(2026, 3, 11),
    "Thu": date(2026, 3, 12),
    "Fri": date(2026, 3, 13),
    "Sat": date(2026, 3, 14),
    "Sun": date(2026, 3, 15),
}

PLACEHOLDERS = {"", "-", "--", "---", "—", "–", "n/a", "tbd"}
NON_LOCATION_PAT = re.compile(r"\b(ticket|jammers|guests|includes)\b", re.IGNORECASE)

ANCHOR_LINKS = {
    "opening night at the ballpark": "https://gdconf.com/gdc-nights/",
    "developer's concert": "https://schedule.gdconf.com/session/3rd-annual-developers-concert/917515",
    "independent games festival": "https://schedule.gdconf.com/session/28th-annual-independent-games-festival-awards/917873",
    "igf awards": "https://schedule.gdconf.com/session/28th-annual-independent-games-festival-awards/917873",
    "game developers choice": "https://schedule.gdconf.com/session/26th-annual-game-developers-choice-awards/917874",
    "festival keynote": "https://schedule.gdconf.com/sessions",
    "festival hall": "https://gdconf.com/festival-hall/",
    "luminaries": "https://gdconf.com/luminaries-speaker-series/",
    "the jam @ gdc": "https://gdconf.com/the-jam-gdc/",
}


def strip_markdown(text: str | None) -> str:
    if text is None:
        return ""
    value = text.strip()
    value = value.replace("\u00a0", " ")
    value = re.sub(r"\*\*([^*]+)\*\*", r"\1", value)
    value = re.sub(r"__([^_]+)__", r"\1", value)
    value = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1 \2", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def normalize_optional(text: str | None) -> str | None:
    value = strip_markdown(text)
    if value.lower() in PLACEHOLDERS:
        return None
    return value


def extract_first_url(text: str | None) -> str | None:
    match = re.search(r"https?://[^\s\]|)]+", text or "")
    if not match:
        return None
    return match.group(0).rstrip(".,)")


def split_markdown_row(line: str) -> list[str]:
    row = line.strip()
    if row.startswith("|"):
        row = row[1:]
    if row.endswith("|"):
        row = row[:-1]
    return [cell.strip() for cell in row.split("|")]


def is_separator_row(cells: Iterable[str]) -> bool:
    cleaned = [c.replace(" ", "") for c in cells]
    return bool(cleaned) and all(re.fullmatch(r":?-+:?", c or "") for c in cleaned)


def slugify(text: str) -> str:
    return re.sub(r"-+", "-", re.sub(r"[^a-z0-9]+", "-", strip_markdown(text).lower())).strip("-")


def normalize_time_token(value: str | None, fallback_meridiem: str | None = None) -> str | None:
    if not value:
        return None
    token = re.sub(r"\s+", "", value.lower())
    match = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?(am|pm)?", token)
    if not match:
        return None
    hour = int(match.group(1))
    minute = match.group(2) or "00"
    meridiem = match.group(3) or fallback_meridiem
    if meridiem:
        return f"{hour}:{minute}{meridiem}"
    return f"{hour}:{minute}"


def extract_time_range(text: str | None) -> tuple[str | None, str | None, str | None]:
    raw = normalize_optional(text)
    if not raw:
        return None, None, None

    range_match = re.search(
        r"(?P<start>\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\s*[–-]\s*(?P<end>\d{1,2}(?::\d{2})?\s*(?:am|pm)?)",
        raw,
        re.IGNORECASE,
    )
    if range_match:
        start_raw = range_match.group("start")
        end_raw = range_match.group("end")
        end_meridiem = re.search(r"(am|pm)", end_raw, re.IGNORECASE)
        start_norm = normalize_time_token(start_raw, end_meridiem.group(1).lower() if end_meridiem else None)
        end_norm = normalize_time_token(end_raw)
        if start_norm and end_norm:
            return f"{start_norm}–{end_norm}", start_norm, end_norm

    single_match = re.search(r"\b(\d{1,2}(?::\d{2})?\s*(?:am|pm))\b", raw, re.IGNORECASE)
    if single_match:
        single_norm = normalize_time_token(single_match.group(1))
        if single_norm:
            return single_norm, single_norm, None

    if re.search(r"\d{1,2}:\d{2}|\b(am|pm)\b", raw, re.IGNORECASE):
        return raw, None, None
    return None, None, None


def to_minutes(time_value: str | None) -> int | None:
    if not time_value:
        return None
    match = re.fullmatch(r"(\d{1,2}):(\d{2})(am|pm)", time_value)
    if not match:
        return None
    hour = int(match.group(1)) % 12
    minute = int(match.group(2))
    if match.group(3) == "pm":
        hour += 12
    return hour * 60 + minute


def to_iso(date_value: str, time_value: str | None) -> str | None:
    if not time_value:
        return None
    match = re.fullmatch(r"(\d{1,2}):(\d{2})(am|pm)", time_value)
    if not match:
        return None
    hour = int(match.group(1)) % 12
    minute = int(match.group(2))
    if match.group(3) == "pm":
        hour += 12
    local_tz = ZoneInfo(TIMEZONE)
    dt = datetime.fromisoformat(date_value).replace(hour=hour, minute=minute, second=0, microsecond=0, tzinfo=local_tz)
    return dt.isoformat()


def weekday_range(start_day: str, end_day: str | None) -> list[date]:
    if start_day not in WEEKDAY_TO_DATE:
        return []
    if not end_day:
        return [WEEKDAY_TO_DATE[start_day]]
    if end_day not in WEEKDAY_TO_DATE:
        return [WEEKDAY_TO_DATE[start_day]]

    start_idx = WEEKDAY_ORDER.index(start_day)
    end_idx = WEEKDAY_ORDER.index(end_day)
    if end_idx < start_idx:
        end_idx = start_idx

    dates: list[date] = []
    for idx in range(start_idx, end_idx + 1):
        day_name = WEEKDAY_ORDER[idx]
        mapped = WEEKDAY_TO_DATE.get(day_name)
        if mapped:
            dates.append(mapped)
    return dates


def expand_schedule_dates(schedule_text: str | None) -> list[date]:
    schedule = normalize_optional(schedule_text)
    if not schedule:
        return []

    if re.search(r"\bgdc\s+week\b", schedule, re.IGNORECASE):
        return [CONFERENCE_START + timedelta(days=offset) for offset in range((CONFERENCE_END - CONFERENCE_START).days + 1)]

    month_match = re.search(
        r"\b(?P<day1>Mon|Tue|Wed|Thu|Fri|Sat|Sun)(?:[–-](?P<day2>Mon|Tue|Wed|Thu|Fri|Sat|Sun))?\s+Mar\s+(?P<num1>\d{1,2})(?:[–-](?P<num2>\d{1,2}))?\b",
        schedule,
    )
    if month_match:
        num1 = int(month_match.group("num1"))
        num2 = int(month_match.group("num2")) if month_match.group("num2") else None
        if num2 and num2 >= num1:
            return [date(2026, 3, day_num) for day_num in range(num1, num2 + 1)]
        return [date(2026, 3, num1)]

    weekday_match = re.search(r"\b(?P<day1>Mon|Tue|Wed|Thu|Fri|Sat|Sun)(?:[–-](?P<day2>Mon|Tue|Wed|Thu|Fri|Sat|Sun))?\b", schedule)
    if weekday_match:
        return weekday_range(weekday_match.group("day1"), weekday_match.group("day2"))

    return []


def extract_location_hint(schedule_text: str | None) -> str | None:
    schedule = normalize_optional(schedule_text)
    if not schedule:
        return None
    match = re.search(r"\(([^)]+)\)", schedule)
    if not match:
        return None
    candidate = strip_markdown(match.group(1))
    if re.search(r"\d|am|pm|one day|mon|tue|wed|thu|fri|sat|sun", candidate, re.IGNORECASE):
        return None
    return normalize_optional(candidate)


def resolve_anchor_link(name: str, url: str | None) -> str | None:
    if url:
        return url
    lowered = name.lower()
    for key, anchor_url in ANCHOR_LINKS.items():
        if key in lowered:
            return anchor_url
    return None


def map_row(headers: list[str], cells: list[str]) -> tuple[dict[str, str], list[str]]:
    row = {header: (cells[idx] if idx < len(cells) else "") for idx, header in enumerate(headers)}
    extras = cells[len(headers):] if len(cells) > len(headers) else []

    header_norm = [h.lower() for h in headers]
    if header_norm == ["event", "schedule", "location", "link"] and len(cells) >= 5:
        if extract_first_url(cells[4]) and not extract_first_url(cells[3]):
            row = {
                "Event": cells[0],
                "Schedule": cells[1],
                "Location": cells[3],
                "Link": cells[4],
            }
            extras = [cells[2], *cells[5:]]

    return row, extras


def build_event(
    *,
    name: str,
    event_date: date,
    time_display: str | None,
    start_time: str | None,
    end_time: str | None,
    location: str | None,
    url: str | None,
    price: str | None,
    notes: str | None,
    section: str,
    from_multiday: bool,
) -> dict:
    note_text = normalize_optional(notes)
    location_text = normalize_optional(location)

    return {
        "name": normalize_optional(name) or "",
        "date": event_date.isoformat(),
        "start_time": normalize_optional(start_time),
        "end_time": normalize_optional(end_time),
        "time_display": normalize_optional(time_display),
        "location": location_text or "",
        "url": normalize_optional(url) or "",
        "price": normalize_optional(price) or "",
        "notes": note_text or "",
        "_section": section,
        "_from_multiday": from_multiday,
    }


def parse_master_markdown(md_path: Path) -> list[dict]:
    events: list[dict] = []

    current_section = ""
    current_date: date | None = None
    current_headers: list[str] | None = None

    for raw_line in md_path.read_text(encoding="utf-8").splitlines():
        heading_match = re.match(r"^##\s+(.+)$", raw_line.strip())
        if heading_match:
            current_section = heading_match.group(1)
            current_headers = None
            current_date = None
            for label, mapped_date in SECTION_DATES.items():
                if current_section.startswith(label):
                    current_date = mapped_date
                    break
            continue

        if not raw_line.strip().startswith("|"):
            current_headers = None
            continue

        cells = [strip_markdown(cell) for cell in split_markdown_row(raw_line)]
        if not cells or is_separator_row(cells):
            continue

        if current_headers is None:
            current_headers = cells
            continue

        if "event" not in {h.lower() for h in current_headers}:
            continue

        row, extras = map_row(current_headers, cells)
        name = normalize_optional(row.get("Event") or row.get("event"))
        if not name:
            continue

        is_multiday_section = current_section.startswith("Multi-Day")

        link_cell = normalize_optional(row.get("Link") or row.get("link"))
        url = extract_first_url(link_cell)
        notes_parts: list[str] = []

        if link_cell and not url:
            notes_parts.append(link_cell)

        for extra in extras:
            val = normalize_optional(extra)
            if not val:
                continue
            maybe_url = extract_first_url(val)
            if maybe_url and not url:
                url = maybe_url
            else:
                notes_parts.append(val)

        date_cell = normalize_optional(row.get("Date") or row.get("date"))
        time_cell = normalize_optional(row.get("Time") or row.get("Schedule") or row.get("time") or row.get("schedule"))
        location_cell = normalize_optional(row.get("Location") or row.get("location"))
        price_cell = normalize_optional(row.get("Price") or row.get("price"))
        distance_cell = normalize_optional(row.get("Distance") or row.get("distance"))
        notes_cell = normalize_optional(row.get("Notes") or row.get("notes"))

        if distance_cell:
            notes_parts.append(f"Distance: {distance_cell}")
        if notes_cell:
            notes_parts.append(notes_cell)

        if is_multiday_section:
            schedule_dates = expand_schedule_dates(time_cell)
            if not schedule_dates:
                schedule_dates = [CONFERENCE_START]

            parsed_display, parsed_start, parsed_end = extract_time_range(time_cell)
            location_hint = extract_location_hint(time_cell)

            location_value = location_cell
            if location_value and ";" in location_value and NON_LOCATION_PAT.search(location_value):
                raw_location, raw_note = location_value.split(";", 1)
                location_value = normalize_optional(raw_location)
                note_fragment = normalize_optional(raw_note)
                if note_fragment:
                    notes_parts.append(note_fragment)
            if location_value and NON_LOCATION_PAT.search(location_value) and location_hint:
                notes_parts.append(f"Location note: {location_value}")
                location_value = location_hint
            elif not location_value and location_hint:
                location_value = location_hint

            for schedule_date in schedule_dates:
                events.append(
                    build_event(
                        name=name,
                        event_date=schedule_date,
                        time_display=parsed_display,
                        start_time=parsed_start,
                        end_time=parsed_end,
                        location=location_value,
                        url=resolve_anchor_link(name, url),
                        price=price_cell,
                        notes=" | ".join(notes_parts) if notes_parts else None,
                        section=current_section,
                        from_multiday=True,
                    )
                )
            continue

        row_dates: list[date] = []
        if current_date:
            row_dates = [current_date]
        if date_cell:
            parsed_dates = expand_schedule_dates(date_cell)
            if parsed_dates:
                row_dates = parsed_dates
        if not row_dates:
            row_dates = [CONFERENCE_START]

        parsed_display, parsed_start, parsed_end = extract_time_range(time_cell)
        location_value = location_cell
        if location_value and ";" in location_value and NON_LOCATION_PAT.search(location_value):
            raw_location, raw_note = location_value.split(";", 1)
            location_value = normalize_optional(raw_location)
            note_fragment = normalize_optional(raw_note)
            if note_fragment:
                notes_parts.append(note_fragment)

        for row_date in row_dates:
            events.append(
                build_event(
                    name=name,
                    event_date=row_date,
                    time_display=parsed_display,
                    start_time=parsed_start,
                    end_time=parsed_end,
                    location=location_value,
                    url=resolve_anchor_link(name, url),
                    price=price_cell,
                    notes=" | ".join(notes_parts) if notes_parts else None,
                    section=current_section,
                    from_multiday=False,
                )
            )

    return events


def event_quality_score(event: dict) -> int:
    score = 0
    if event.get("url"):
        score += 4
    if event.get("location"):
        score += 2
    if event.get("start_time") or event.get("time_display"):
        score += 2
    if event.get("notes"):
        score += 1
    if not event.get("_from_multiday"):
        score += 2
    return score


def names_are_similar(name_a: str, name_b: str) -> bool:
    slug_a = slugify(name_a)
    slug_b = slugify(name_b)
    if slug_a == slug_b:
        return True
    if slug_a in slug_b or slug_b in slug_a:
        return True

    stopwords = {"the", "a", "an", "and", "of", "at", "in", "with", "for", "to"}
    tokens_a = {t for t in re.findall(r"[a-z0-9]+", name_a.lower()) if t not in stopwords}
    tokens_b = {t for t in re.findall(r"[a-z0-9]+", name_b.lower()) if t not in stopwords}
    if not tokens_a or not tokens_b:
        return False

    intersection = tokens_a.intersection(tokens_b)
    union = tokens_a.union(tokens_b)
    similarity = len(intersection) / len(union)
    return similarity >= 0.40


def dedupe_events(events: list[dict]) -> list[dict]:
    deduped: dict[tuple, dict] = {}

    for event in events:
        name_key = slugify(event["name"])
        date_key = event["date"]
        start_key = (event.get("start_time") or "").lower()
        end_key = (event.get("end_time") or "").lower()
        display_key = (event.get("time_display") or "").lower()

        if start_key or end_key:
            dedupe_key = (name_key, date_key, start_key, end_key)
        elif display_key:
            dedupe_key = (name_key, date_key, display_key)
        else:
            dedupe_key = (name_key, date_key, (event.get("location") or "").lower())

        existing = deduped.get(dedupe_key)
        if existing is None or event_quality_score(event) > event_quality_score(existing):
            deduped[dedupe_key] = event

    unique = list(deduped.values())

    # Secondary pass: collapse alias rows that share date + URL + time window.
    grouped_by_url: dict[tuple, list[dict]] = {}
    for event in unique:
        url = event.get("url")
        if not url:
            grouped_by_url[(id(event),)] = [event]
            continue
        group_key = (
            event["date"],
            url,
            event.get("start_time") or "",
            event.get("end_time") or "",
            event.get("time_display") or "",
        )
        grouped_by_url.setdefault(group_key, []).append(event)

    collapsed: list[dict] = []
    for group in grouped_by_url.values():
        if len(group) == 1:
            collapsed.append(group[0])
            continue

        should_collapse = any(item.get("_from_multiday") for item in group)
        if not should_collapse:
            should_collapse = all(names_are_similar(group[0]["name"], other["name"]) for other in group[1:])

        if not should_collapse:
            collapsed.extend(group)
            continue

        best_source = max(
            group,
            key=lambda item: (
                event_quality_score(item),
                len(item.get("name") or ""),
                len(item.get("location") or ""),
            ),
        )
        best = best_source.copy()

        for item in group:
            if item is best_source:
                continue
            if not best.get("location") and item.get("location"):
                best["location"] = item["location"]
            if not best.get("price") and item.get("price"):
                best["price"] = item["price"]
            if item.get("notes"):
                if not best.get("notes"):
                    best["notes"] = item["notes"]
                elif item["notes"] not in best["notes"]:
                    best["notes"] = f"{best['notes']} | {item['notes']}"

        collapsed.append(best)

    def sort_key(event: dict) -> tuple:
        minutes = to_minutes(event.get("start_time"))
        minute_key = minutes if minutes is not None else 10**9
        return (event["date"], minute_key, event["name"].lower())

    collapsed.sort(key=sort_key)
    return collapsed


def infer_is_free(price: str | None) -> bool | None:
    if not price:
        return None
    lowered = price.lower()
    if "free" in lowered:
        return True
    if re.search(r"\$|€|£|\d", lowered):
        return False
    return None


def build_tags(event: dict) -> list[str]:
    text = f"{event['name']} {event.get('notes','')} {event.get('url','')}".lower()
    tags = {"gdc", "gdc2026", "side-event"}

    if "party" in text:
        tags.add("party")
    if "mixer" in text:
        tags.add("mixer")
    if "meetup" in text:
        tags.add("meetup")
    if "audio" in text:
        tags.add("audio")
    if "student" in text:
        tags.add("students")
    if "affiliate" in text:
        tags.add("affiliate")
    if "gdconf.com" in text or "schedule.gdconf.com" in text:
        tags.add("official")

    return sorted(tags)


def build_external_id(event: dict) -> str:
    slug = slugify(event["name"])
    start_fragment = (event.get("start_time") or "na").replace(":", "")
    return f"{SOURCE_ID}:{event['date']}:{slug}:{start_fragment}"


def build_planwtf_events(events: list[dict], compiled_date: str) -> list[dict]:
    out: list[dict] = []

    for event in events:
        start_at = to_iso(event["date"], event.get("start_time"))
        end_at = to_iso(event["date"], event.get("end_time"))

        if start_at and end_at:
            start_dt = datetime.fromisoformat(start_at)
            end_dt = datetime.fromisoformat(end_at)
            if end_dt <= start_dt:
                end_dt += timedelta(days=1)
            end_at = end_dt.isoformat()

        external_id = build_external_id(event)
        out.append(
            {
                "id": external_id.replace(":", "-"),
                "external_id": external_id,
                "source": SOURCE_ID,
                "conference": CONFERENCE,
                "title": event["name"],
                "slug": slugify(event["name"]),
                "start_date": event["date"],
                "end_date": event["date"],
                "start_time": event.get("start_time"),
                "end_time": event.get("end_time"),
                "time_display": event.get("time_display"),
                "start_at": start_at,
                "end_at": end_at,
                "all_day": not bool(event.get("start_time")),
                "timezone": TIMEZONE,
                "venue": event.get("location") or None,
                "location_text": event.get("location") or None,
                "city": "San Francisco",
                "region": "CA",
                "country": "US",
                "url": event.get("url") or None,
                "price_text": event.get("price") or None,
                "is_free": infer_is_free(event.get("price")),
                "notes": event.get("notes") or None,
                "tags": build_tags(event),
                "compiled": compiled_date,
            }
        )

    return out


def generate_venue_reference(events: list[dict]) -> list[dict]:
    counts: dict[str, int] = {}
    for event in events:
        location = normalize_optional(event.get("location"))
        if not location:
            continue
        counts[location] = counts.get(location, 0) + 1

    venues = [{"location": location, "event_count": count} for location, count in counts.items()]
    venues.sort(key=lambda item: (-item["event_count"], item["location"].lower()))
    return venues


def sql_literal(value):
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value).replace("'", "''")
    return f"'{text}'"


def write_sql_seed(plan_events: list[dict], sql_path: Path) -> None:
    header = """-- Generated by source/parse_gdc_to_planwtf.py
-- Seed table for direct local import into Postgres/Supabase.

BEGIN;

CREATE TABLE IF NOT EXISTS public.planwtf_external_events (
  external_id text PRIMARY KEY,
  source text NOT NULL,
  conference text NOT NULL,
  title text NOT NULL,
  slug text NOT NULL,
  start_date date NOT NULL,
  end_date date,
  start_time text,
  end_time text,
  time_display text,
  start_at timestamptz,
  end_at timestamptz,
  all_day boolean NOT NULL DEFAULT false,
  timezone text NOT NULL,
  venue text,
  location_text text,
  city text,
  region text,
  country text,
  url text,
  price_text text,
  is_free boolean,
  notes text,
  tags jsonb NOT NULL DEFAULT '[]'::jsonb,
  raw_event jsonb NOT NULL,
  compiled date NOT NULL,
  imported_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_planwtf_external_events_start_at ON public.planwtf_external_events (start_at);
CREATE INDEX IF NOT EXISTS idx_planwtf_external_events_source ON public.planwtf_external_events (source);

INSERT INTO public.planwtf_external_events (
  external_id,
  source,
  conference,
  title,
  slug,
  start_date,
  end_date,
  start_time,
  end_time,
  time_display,
  start_at,
  end_at,
  all_day,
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
  raw_event,
  compiled
)
VALUES
"""

    rows = []
    for event in plan_events:
        raw_payload = {
            "source": event["source"],
            "external_id": event["external_id"],
            "title": event["title"],
            "start_date": event["start_date"],
            "start_time": event["start_time"],
            "end_time": event["end_time"],
            "time_display": event["time_display"],
            "venue": event["venue"],
            "url": event["url"],
            "price_text": event["price_text"],
            "notes": event["notes"],
            "tags": event["tags"],
        }

        row = "(" + ", ".join(
            [
                sql_literal(event["external_id"]),
                sql_literal(event["source"]),
                sql_literal(event["conference"]),
                sql_literal(event["title"]),
                sql_literal(event["slug"]),
                sql_literal(event["start_date"]),
                sql_literal(event["end_date"]),
                sql_literal(event["start_time"]),
                sql_literal(event["end_time"]),
                sql_literal(event["time_display"]),
                sql_literal(event["start_at"]),
                sql_literal(event["end_at"]),
                sql_literal(event["all_day"]),
                sql_literal(event["timezone"]),
                sql_literal(event["venue"]),
                sql_literal(event["location_text"]),
                sql_literal(event["city"]),
                sql_literal(event["region"]),
                sql_literal(event["country"]),
                sql_literal(event["url"]),
                sql_literal(event["price_text"]),
                sql_literal(event["is_free"]),
                sql_literal(event["notes"]),
                f"{sql_literal(json.dumps(event['tags'], ensure_ascii=False))}::jsonb",
                f"{sql_literal(json.dumps(raw_payload, ensure_ascii=False))}::jsonb",
                sql_literal(event["compiled"]),
            ]
        ) + ")"
        rows.append(row)

    footer = """
ON CONFLICT (external_id)
DO UPDATE SET
  source = EXCLUDED.source,
  conference = EXCLUDED.conference,
  title = EXCLUDED.title,
  slug = EXCLUDED.slug,
  start_date = EXCLUDED.start_date,
  end_date = EXCLUDED.end_date,
  start_time = EXCLUDED.start_time,
  end_time = EXCLUDED.end_time,
  time_display = EXCLUDED.time_display,
  start_at = EXCLUDED.start_at,
  end_at = EXCLUDED.end_at,
  all_day = EXCLUDED.all_day,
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
  raw_event = EXCLUDED.raw_event,
  compiled = EXCLUDED.compiled,
  updated_at = now();

COMMIT;
"""

    sql_path.write_text(header + ",\n".join(rows) + footer, encoding="utf-8")


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in fieldnames})


def main() -> None:
    source_dir = Path(__file__).resolve().parent
    repo_root = source_dir.parent
    data_dir = repo_root / "data"
    sql_dir = repo_root / "sql"

    data_dir.mkdir(parents=True, exist_ok=True)
    sql_dir.mkdir(parents=True, exist_ok=True)

    md_path = source_dir / "gdc_2026_master_list.md"
    if not md_path.exists():
        raise FileNotFoundError(f"Missing source file: {md_path}")

    compiled_date = datetime.now(tz=ZoneInfo("UTC")).date().isoformat()

    parsed_events = parse_master_markdown(md_path)
    events = dedupe_events(parsed_events)

    canonical_payload = {
        "conference": CONFERENCE,
        "conference_dates": CONFERENCE_DATE_RANGE,
        "venue": VENUE,
        "compiled": compiled_date,
        "event_count": len(events),
        "events": [
            {
                "name": event["name"],
                "date": event["date"],
                "start_time": event.get("start_time"),
                "end_time": event.get("end_time"),
                "time_display": event.get("time_display"),
                "location": event.get("location") or "",
                "url": event.get("url") or "",
                "price": event.get("price") or "",
                "notes": event.get("notes") or "",
            }
            for event in events
        ],
    }

    (data_dir / "gdc_2026_events.json").write_text(json.dumps(canonical_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    write_csv(
        data_dir / "gdc_2026_events.csv",
        canonical_payload["events"],
        ["name", "date", "time_display", "start_time", "end_time", "location", "url", "price", "notes"],
    )

    venues = generate_venue_reference(canonical_payload["events"])
    (data_dir / "gdc_2026_venues_reference.json").write_text(json.dumps(venues, indent=2, ensure_ascii=False), encoding="utf-8")

    plan_events = build_planwtf_events(canonical_payload["events"], compiled_date)
    plan_payload = {
        "conference": CONFERENCE,
        "conference_dates": CONFERENCE_DATE_RANGE,
        "venue": VENUE,
        "compiled": compiled_date,
        "source": SOURCE_ID,
        "timezone": TIMEZONE,
        "event_count": len(plan_events),
        "events": plan_events,
    }
    (data_dir / "planwtf_gdc_2026_events.json").write_text(json.dumps(plan_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    csv_ready = []
    for event in plan_events:
        row = dict(event)
        row["tags"] = json.dumps(event["tags"], ensure_ascii=False)
        csv_ready.append(row)

    write_csv(
        data_dir / "planwtf_gdc_2026_events.csv",
        csv_ready,
        [
            "id",
            "external_id",
            "source",
            "conference",
            "title",
            "slug",
            "start_date",
            "end_date",
            "start_time",
            "end_time",
            "time_display",
            "start_at",
            "end_at",
            "all_day",
            "timezone",
            "venue",
            "location_text",
            "city",
            "region",
            "country",
            "url",
            "price_text",
            "is_free",
            "notes",
            "tags",
            "compiled",
        ],
    )

    write_sql_seed(plan_events, sql_dir / "001_planwtf_gdc_2026_seed.sql")

    print(f"Wrote {data_dir / 'gdc_2026_events.json'} ({len(events)} events)")
    print(f"Wrote {data_dir / 'gdc_2026_events.csv'}")
    print(f"Wrote {data_dir / 'gdc_2026_venues_reference.json'} ({len(venues)} venues)")
    print(f"Wrote {data_dir / 'planwtf_gdc_2026_events.json'} ({len(plan_events)} events)")
    print(f"Wrote {data_dir / 'planwtf_gdc_2026_events.csv'}")
    print(f"Wrote {sql_dir / '001_planwtf_gdc_2026_seed.sql'}")


if __name__ == "__main__":
    main()
