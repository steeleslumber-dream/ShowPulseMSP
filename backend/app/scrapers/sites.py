"""Free per-site readers (no LLM). Venues that share a website platform share a reader."""
import base64
import re
from datetime import date, datetime, time, timedelta
from urllib.parse import quote, urljoin
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from dateutil.rrule import rrulestr

from ..config import PACIFIC, show_day

MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
_MONTH_DAY = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*(\d{1,2})(?:st|nd|rd|th)?(?:,?\s*(20\d\d))?", re.I)
_TIME = re.compile(r"\b(\d{1,2})(?::(\d\d))?\s*([ap])\.?m\b", re.I)
_SKIP = re.compile(r"\b(comedy|comedian|stand-?up|movie|film|screening|podcast|trivia|pinball|bingo|history (&|and )?\s*art tour|science pub|forest pub|karaoke competition|^updating$|"
                   r"viewing party|watch party|record sale|merch|private event|cancell?ed|postponed)\b", re.I)
_ART = re.compile(r"\b(art (show|market|fair|walk|opening)|exhibit(ion)?|gallery)\b", re.I)


def infer_date(month: int, day: int, year: int | None = None) -> str | None:
    """Listings often omit the year: take the next time that month/day comes round."""
    today = show_day()
    for y in [year] if year else [today.year, today.year + 1]:
        try:
            found = date(y, month, day)
        except ValueError:
            continue
        if year or found >= today - timedelta(days=2):
            return found.isoformat()
    return None


def parse_date(text: str) -> str | None:
    m = _MONTH_DAY.search(text or "")
    return infer_date(MONTHS[m[1].lower()], int(m[2]), int(m[3]) if m[3] else None) if m else None


def parse_time(text: str) -> str | None:
    """Show time if labelled, otherwise the last time listed."""
    text = text or ""
    after_show = re.split(r"show\s*:", text, maxsplit=1, flags=re.I)
    found = _TIME.findall(after_show[-1]) or _TIME.findall(text)
    if not found:
        return None
    h, m, half = found[0] if len(after_show) > 1 else found[-1]
    if not 1 <= int(h) <= 12:
        return None
    return f"{int(h) % 12 + (12 if half.lower() == 'p' else 0):02d}:{m or '00'}"


def text_of(node, selector: str) -> str:
    hit = node.select_one(selector) if node else None
    return " ".join(hit.get_text(" ", strip=True).split()) if hit else ""


def event(venue, title, day, time=None, price=None, age=None, url=None) -> dict | None:
    if not title or not day or _SKIP.search(title):
        return None
    return {"venue": venue.name, "title": title[:300], "date": day, "time": time, "price": (price or None) and price[:80],
            "age_limit": (age or None) and age[:40], "event_type": "art" if _ART.search(title) else "music",
            "source_url": urljoin(venue.calendar_url, url) if url else venue.calendar_url}


def _href(node, selector):
    hit = node.select_one(selector) if node else None
    return hit.get("href") if hit else None


def upcoming(month: int, day: int) -> str | None:
    """For listings that also show past days of the current month."""
    today = show_day()
    try:
        found = date(today.year + (month < today.month), month, day)
    except ValueError:
        return None
    return found.isoformat() if found >= today - timedelta(days=1) else None


def _plain(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower().removeprefix("the ").replace("&", "and"))


# Rooms named on First Avenue's own all-venue calendar
FIRST_AVE = {"first-avenue": "First Avenue", "fine-line": "Fine Line", "7th-st-entry": "7th St Entry",
             "palace": "Palace Theatre", "fitzgerald": "Fitzgerald Theater", "turf-club": "Turf Club",
             "amsterdam": "Amsterdam Bar & Hall", "clown-lounge": "Clown Lounge"}


def first_avenue(venue, soup):
    want = _plain(FIRST_AVE[venue.id])
    for n in soup.select(".show_list_item"):
        if _plain(text_of(n, ".venue_name")) != want:
            continue
        month = MONTHS.get(text_of(n, ".date_container .month")[:3].lower())
        number = text_of(n, ".date_container .day")
        day = upcoming(month, int(number)) if month and number.isdigit() else None
        yield event(venue, text_of(n, ".show_name h4"), day, url=_href(n, ".show_name h4 a"))


def cabooze(venue, soup):
    for n in soup.select(".rhpSingleEvent"):
        if "cabooze" not in (text_of(n, ".venueLink") or "cabooze").lower():
            continue
        yield event(venue, text_of(n, "#eventTitle h2, #eventTitle"), parse_date(text_of(n, ".singleEventDate")),
                    parse_time(text_of(n, ".eventDoorStartDate")), text_of(n, "[class*=rhp-event__cost-text]"),
                    text_of(n, ".eventAgeRestriction"), _href(n, "a#eventTitle"))


def cedar(venue, soup):
    for n in soup.select("article.eventlist-event--upcoming"):
        if "cedar" not in text_of(n, ".eventlist-meta-address").lower():
            continue  # Cedar also presents shows in other rooms
        when = n.select_one("time.event-date")
        yield event(venue, text_of(n, ".eventlist-title"), when.get("datetime") if when else None,
                    parse_time(text_of(n, ".event-time-localized-start, .event-time-12hr")), url=_href(n, ".eventlist-title a"))


def hook_and_ladder(venue, soup):
    for n in soup.select("li.event-row"):
        day = parse_date(f"{text_of(n, '.row-month')} {text_of(n, '.row-day')}")
        yield event(venue, text_of(n, "h3"), day, parse_time(text_of(n, ".event-row-meta")), url=_href(n, "a"))


def icehouse(venue, soup):
    for n in soup.select(".show-card"):
        url = _href(n, "a.show-link") or ""
        day = re.search(r"/(20\d\d-\d\d-\d\d)", url)
        text = n.get_text(" ", strip=True)
        show = re.search(r"(\d{1,2}(?::\d\d)?\s*[ap]m)\s*show", text, re.I)
        price = re.search(r"\$\d+(?:\.\d\d)?", text)
        yield event(venue, text_of(n, "h2"), day[1] if day else None, parse_time(show[1]) if show else None,
                    price[0] if price else None, url=url)


def underground(venue, soup):
    for n in soup.select(".dice_events article"):
        title = n.select_one(".dice_event-title")
        if not title:
            continue
        when = title.find_next_sibling("div")
        m = re.search(r"(\d{1,2})\s+([A-Z][a-z]{2})\s+(20\d\d)", when.get_text() if when else "")
        day = infer_date(MONTHS[m[2].lower()], int(m[1]), int(m[3])) if m else None
        yield event(venue, title.get_text(" ", strip=True), day, parse_time(when.get_text()) if when else None,
                    text_of(n, ".dice_price"), url=title.get("href"))


_NOT_MUSIC = re.compile(r"\bvs\.?\s|\bon ice\b|jamboree|monster jam|wrestl|\bwwe\b|tournament|hockey|basketball|"
                        r"\bexpo\b|fashion|supershow|graduation|convention", re.I)


def event_items(venue, soup):
    """Grand Casino Arena, Roy Wilkins Auditorium (same ticketing website)."""
    for n in soup.select(".eventItem"):
        room = text_of(n, ".venue_title")
        title = text_of(n, "h3.title")
        if (venue.id == "roy-wilkins" and "wilkins" not in room.lower()) or "team" in n.get("class", []) or _NOT_MUSIC.search(title):
            continue
        day = parse_date(text_of(n, ".date .m-date__singleDate, .date .m-date__rangeFirst"))
        yield event(venue, title, day, url=_href(n, "h3.title a"))


def berlin(venue, soup):
    for n in soup.select(".summary-item-record-type-event"):
        clock = text_of(n, ".event-time-12hr").split("\u2013")[0]
        yield event(venue, text_of(n, ".summary-title-link"), parse_date(text_of(n, "time.summary-metadata-item--date")),
                    parse_time(clock), url=_href(n, ".summary-title-link"))


def hennepin(venue, soup):
    """Orpheum and Pantages: concerts only, not Broadway or comedy."""
    for n in soup.select(".item-card"):
        tags = text_of(n, "h3")
        if "concert" not in tags.lower() or venue.id not in tags.lower():
            continue
        yield event(venue, text_of(n, "h4"), parse_date(n.get_text(" ", strip=True)), url=_href(n, "a"))


def green_room(venue, soup):
    for a in soup.select("a[href*='/shows/']"):
        if not re.search(r"-\d+$", a["href"]):
            continue
        card = a
        while card.parent and len(card.parent.select("a[href*='/shows/']")) == 1:
            card = card.parent
        parts = list(card.stripped_strings)
        month = next((i for i, x in enumerate(parts) if x[:3].lower() in MONTHS and len(x) <= 4), None)
        if not month or month + 1 >= len(parts) or not parts[month - 1].isdigit():
            continue
        day = upcoming(MONTHS[parts[month][:3].lower()], int(parts[month - 1]))
        line = " ".join(parts[month + 1:])
        yield event(venue, parts[month + 1], day, parse_time(line), "Free" if re.search(r"\bFree\b", line) else None,
                    url=a["href"])


def pillar(venue, soup):
    """Music nights are sold as products named music-<act>-MM-DD-YYYY."""
    for a in soup.select("a[href*='/products/music-']"):
        m = re.search(r"/products/music-(.+?)-(\d{1,2})-(\d{1,2})-(20\d\d)", a["href"])
        if not m:
            continue
        day = infer_date(int(m[2]), int(m[3]), int(m[4]))
        yield event(venue, m[1].replace("-", " ").title(), day, url=a["href"])


READERS = {**{v: first_avenue for v in FIRST_AVE}, "cabooze": cabooze, "cedar": cedar,
           "hook-and-ladder": hook_and_ladder, "icehouse": icehouse, "underground": underground,
           "grand-casino-arena": event_items, "roy-wilkins": event_items, "berlin": berlin,
           "orpheum": hennepin, "pantages": hennepin, "green-room": green_room, "pillar-forum": pillar}


def _ics_time(line: str) -> tuple[datetime, bool]:
    """A DTSTART-style line as Central wall time, plus whether it has a clock time."""
    value = line.split(":", 1)[1].strip()
    if "T" not in value:
        return datetime.strptime(value[:8], "%Y%m%d"), False
    found = datetime.strptime(value[:15], "%Y%m%dT%H%M%S")
    if value.endswith("Z"):
        found = found.replace(tzinfo=ZoneInfo("UTC")).astimezone(PACIFIC).replace(tzinfo=None)
    return found, True


def google_calendar(venue, text: str, days: int = 180):
    """Venues that publish a public Google Calendar (Bunker's, Driftwood)."""
    start = datetime.combine(show_day(), time())
    end = start + timedelta(days=days)
    blocks = []
    for raw in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", re.sub(r"\r?\n[ \t]", "", text), re.S):
        fields: dict[str, list[str]] = {}
        for line in raw.strip().splitlines():
            fields.setdefault(re.split(r"[;:]", line, maxsplit=1)[0], []).append(line.strip())
        blocks.append(fields)
    value = lambda f, k: f[k][0].split(":", 1)[1] if k in f else ""
    moved = {(value(f, "UID"), _ics_time(f["RECURRENCE-ID"][0])[0]) for f in blocks if "RECURRENCE-ID" in f}
    for f in blocks:
        if "DTSTART" not in f or value(f, "STATUS") == "CANCELLED":
            continue
        first, timed = _ics_time(f["DTSTART"][0])
        if "RRULE" in f:
            rule = re.sub(r"(UNTIL=\d{8}(T\d{6})?)Z", r"\1", value(f, "RRULE"))
            skip = {_ics_time("X:" + v)[0] for line in f.get("EXDATE", []) for v in line.split(":", 1)[1].split(",")}
            uid = value(f, "UID")
            when = [d for d in rrulestr(rule, dtstart=first).between(start, end, inc=True)
                    if d not in skip and (uid, d) not in moved]
        else:
            when = [first] if start <= first <= end else []
        title = value(f, "SUMMARY").replace("\\,", ",").replace("\\;", ";").strip()
        for d in when:
            found = event(venue, title, d.date().isoformat(), d.strftime("%H:%M") if timed else None)
            if found and "closed" not in title.lower():
                yield found


def _feed(calendar_id: str) -> str:
    return f"https://calendar.google.com/calendar/ical/{quote(calendar_id)}/public/basic.ics"


FEEDS = {
    "bunkers": _feed("js94epu90r2et31aopons1ifm8@group.calendar.google.com"),
    "driftwood": _feed(base64.b64decode("N2JlNTYzYTQ1ZGY3ZDQ2MGIzZTAyN2Q3YTkwODYyYTNjM2U4NzIwYTEzNjE4Y2VlZTQ2ZjYyZGQ0MzgwODQyMEBncm91cC5jYWxlbmRhci5nb29nbGUuY29t").decode()),
}


def keep(venue, events: list[dict]) -> list[dict]:
    if venue.id == "landmark-center":  # mostly talks and tours; keep the music
        return [e for e in events if re.search(r"concert|music|jazz|choir|chorus|orchestra|quartet|recital|sing", e["title"], re.I)]
    return events


def read(venue, html: str) -> list[dict]:
    if venue.id in FEEDS:
        return list(google_calendar(venue, html))
    found = READERS[venue.id](venue, BeautifulSoup(html, "html.parser"))
    return [e for e in found if e]


def _months_ahead(count: int) -> list[tuple[int, int]]:
    today = show_day()
    return [(today.year + (today.month - 1 + i) // 12, (today.month - 1 + i) % 12 + 1) for i in range(1, count + 1)]


def next_pages(venue, html: str) -> list[str]:
    if venue.id in FIRST_AVE:
        return [f"{venue.calendar_url}?start_date={y}{m:02d}01" for y, m in _months_ahead(6)]
    if venue.id == "dakota":
        return [f"{venue.calendar_url}{y}-{m:02d}/" for y, m in _months_ahead(3)]
    return []
