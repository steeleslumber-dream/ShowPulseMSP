"""Venues that block automated visits, listed through the official JamBase Data API (Developer plan).

    python jambase.py OUT.json     add JamBase shows to a copy of the published events.json

JamBase's terms forbid redistributing its data, so these shows are only added to the built site and
are never committed to the repository. Needs JAMBASE_API_KEY; without it nothing changes.
"""
import json
import os
import sys
from datetime import timedelta
from pathlib import Path

import httpx

from app.config import show_day
from app.dedup import dedup_key

API = "https://api.data.jambase.com/v3"
VENUE_IDS = {  # JamBase venue id -> ours
    "jambase:3968167": "mystic-lake",
    "jambase:6029239": "fillmore",
    "jambase:64409": "varsity",
    "jambase:329352": "orchestra-hall",
    "jambase:7673465": "the-loft",
    "jambase:7574966": "ledge-amp",
    "jambase:70074": "skyway-theatre",
    "jambase:390001": "skyway-theatre",   # Studio B
    "jambase:9106638": "skyway-theatre",  # The Lyric
    "jambase:389966": "skyway-theatre",   # The Belmore / New Skyway Lounge
}
ROOMS = {"jambase:390001": "Studio B", "jambase:9106638": "The Lyric", "jambase:389966": "The Belmore"}
MAX_PAGES = 4       # hard cap on calls per run
KEEP_IN_RESERVE = 100  # stop well short of the monthly allowance: extra calls cost money
GENRES = {"blues": "Jazz & Blues", "jazz": "Jazz & Blues", "bluegrass": "Folk & Country",
          "country-music": "Folk & Country", "folk": "Folk & Country", "classical": "Classical",
          "edm": "Electronic", "hip-hop-rap": "Hip-Hop & R&B", "rhythm-and-blues-soul": "Hip-Hop & R&B",
          "indie": "Indie & Alternative", "latin": "World & Latin", "reggae": "World & Latin",
          "metal": "Metal", "pop": "Pop", "punk": "Punk", "rock": "Rock"}


def to_row(e: dict) -> dict | None:
    place = e.get("location") or {}
    venue = VENUE_IDS.get(place.get("identifier"))
    start = str(e.get("startDate") or "")
    if not venue or len(start) < 10 or e.get("@type") not in ("Concert", "Festival") \
            or e.get("eventStatus") in ("cancelled", "postponed"):
        return None
    title = e.get("x-customTitle") or str(e.get("name") or "").removesuffix(f" at {place.get('name')}")
    if not title:
        return None
    if room := ROOMS.get(place.get("identifier")):
        title = f"{title} ({room})"
    offers = e.get("offers") or []
    primary = [o for o in offers if o.get("category") == "ticketingLinkPrimary"] or offers
    url = next((o["url"] for o in primary if o.get("url")), None) or e.get("url")  # used exactly as returned
    acts = e.get("performer") or []
    head = next((a for a in acts if a.get("x-isHeadliner")), acts[0] if acts else {})
    time = start[11:16] if len(start) >= 16 and start[11:16] != "00:00" else None
    return {"dedup_key": dedup_key(venue, start[:10], title), "venue_id": venue, "title": title[:300],
            "date": start[:10], "time": time, "price": None, "age_limit": None, "event_type": "music",
            "source": "jambase", "source_url": url, "source_urls": [url], "is_demo": False,
            "artist": head.get("name"), "genre": next((GENRES[g] for g in head.get("genre") or [] if g in GENRES), None),
            "added": e.get("datePublished")}


def fetch(key: str) -> list[dict]:
    with httpx.Client(headers={"Authorization": f"Bearer {key}"}, timeout=30) as client:
        quota = client.get(f"{API}/quota")
        quota.raise_for_status()
        left = quota.json().get("remainingCalls", 0)
        if left < KEEP_IN_RESERVE:
            raise RuntimeError(f"only {left} JamBase calls left this month; skipping to avoid charges")
        events = []
        for page in range(1, MAX_PAGES + 1):
            r = client.get(f"{API}/events", params={"venueId": "|".join(VENUE_IDS), "perPage": 100,
                                                    "page": page, "eventDateFrom": show_day().isoformat()})
            r.raise_for_status()
            events += r.json().get("events", [])
            if page >= (r.json().get("pagination") or {}).get("totalPages", 1):
                break
        return events


def merge(data: dict, rows: list[dict]) -> dict:
    have = {e["dedup_key"] for e in data["events"]}
    since = (show_day() - timedelta(days=1)).isoformat()
    for row in rows:
        if row and row["date"] >= since and row["dedup_key"] not in have:
            have.add(row["dedup_key"])
            data["events"].append(row)
    data["events"].sort(key=lambda e: (e["date"], e["time"] is None, e["time"] or "", e["title"]))
    return data


def main(path: Path):
    key = os.getenv("JAMBASE_API_KEY")
    if not key:
        return print("JamBase: no key; skipped")
    try:
        rows = [to_row(e) for e in fetch(key)]
    except Exception as exc:  # the rest of the site still publishes
        return print(f"::warning::JamBase skipped: {type(exc).__name__}: {exc}"[:300])
    data = json.loads(path.read_text())
    before = len(data["events"])
    path.write_text(json.dumps(merge(data, rows), ensure_ascii=False) + "\n")
    print(f"JamBase: added {len(data['events']) - before} shows")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
