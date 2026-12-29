"""Free per-site readers (no LLM). Venues that share a website platform share a reader."""
import base64
import json
import re
from datetime import date, datetime, timedelta
from urllib.parse import urljoin

from bs4 import BeautifulSoup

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
             "amsterdam": "Amsterdam Bar & Hall", "armory": "Armory", "clown-lounge": "Clown Lounge"}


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
                        r"rodeo|stunt show|globetrotters|unrivaled|volleyball|disney|dancing with|\bgolf\b|hyrox|\bdraft\b|ncaa|touchdown|warm-up|home \+|\bv\.\s|"
                        r"\bexpo\b|fashion|derby|cheer|championship|supershow|graduation|convention", re.I)


def event_items(venue, soup):
    """The arenas and Roy Wilkins Auditorium (same website platform)."""
    for n in soup.select(".eventItem"):
        room = text_of(n, ".venue_title")
        title = text_of(n, "h3.title")
        if (venue.id == "roy-wilkins" and "wilkins" not in room.lower()) or "team" in n.get("class", []) or _NOT_MUSIC.search(title):
            continue
        when = text_of(n, ".date .m-date__singleDate, .date .m-date__rangeFirst").replace(" ,", ",")
        day = parse_date(when)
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


def crooners(venue, soup):
    """The calendar page carries every show as JSON."""
    tag = soup.select_one("script.eventbriteEventListing__data")
    data = json.loads(tag.string) if tag else []
    rooms = next((x for x in data if isinstance(x, dict)), {})
    for show in next((x for x in data if isinstance(x, list)), []):
        start = datetime.fromtimestamp(show["start"], PACIFIC)
        if start.date() < show_day() - timedelta(days=1):
            continue
        room = rooms.get(str(show.get("venue")))
        title = f"{show['title']} ({room})" if room else show["title"]
        yield event(venue, title, start.date().isoformat(), start.strftime("%H:%M"), show.get("price"), url=show.get("url"))


def state_fair(venue, soup):
    for n in soup.select(".grandstand_excerpt"):
        yield event(venue, text_of(n, "h3"), parse_date(text_of(n, "p")), parse_time(text_of(n, "p")),
                    (re.search(r"\$[\d.]+ - \$[\d.]+", text_of(n, ".prices")) or [None])[0], url=_href(n, "p a"))


def ordway(venue, soup):
    """Concerts and classical only, not Broadway."""
    for n in soup.select(".event-item"):
        if not re.search(r"Concert|Classical", text_of(n, ".genre")):
            continue
        yield event(venue, text_of(n, "h4.title"), parse_date(text_of(n, ".sub-title")), url=_href(n, "h4.title a"))


def bunkers(venue, soup):
    """A plain text list: "Tue, Dec 29 - Band"."""
    parts = list(soup.stripped_strings)
    for i, part in enumerate(parts[:-2]):
        if re.fullmatch(r"(Mon|Tue|Wed|Thu|Fri|Sat|Sun), [A-Z][a-z]{2} \d{1,2}", part) and parts[i + 1] == "-":
            if "closed" not in parts[i + 2].lower():
                yield event(venue, parts[i + 2], parse_date(part))


def events_calendar(venue, soup):
    """White Squirrel and MetroNOME run the same WordPress calendar."""
    for n in soup.select("li.tribe-events-calendar-list__event-row"):
        title = text_of(n, ".tribe-events-calendar-list__event-title")
        if re.search(r"happy hour|league night|bogo", title, re.I):
            continue  # taproom specials, not shows
        tag = n.select_one("time.tribe-events-calendar-list__event-date-tag-datetime")
        start = text_of(n, ".tribe-events-calendar-list__event-datetime").split("@")[-1].split(" - ")[0]
        yield event(venue, title, tag.get("datetime") if tag else None, parse_time(start),
                    url=_href(n, "a.tribe-events-calendar-list__event-title-link"))


def club_331(venue, soup):
    """One block per day, holding one paragraph per act with its time."""
    for n in soup.select("div.event"):
        day = parse_date(f"{text_of(n, '.event-date .month')} {text_of(n, '.event-date .date')}")
        for p in n.select(".event-content p"):
            text = " ".join(p.get_text(" ", strip=True).split())
            clock = re.search(r"\b(\d{1,2})(?::(\d\d))?\s*(?:[ap]m)?\s*(?:-\s*\d{1,2}(?::\d\d)?\s*)?([ap])m\b", text, re.I)
            if not clock:
                continue  # notes without a set time
            when = parse_time(f"{clock[1]}:{clock[2] or '00'} {clock[3]}m")
            yield event(venue, text[:clock.start()].strip(" -|,"), day, when, url=_href(p, "a"))


def music_cafe(venue, soup):
    """A table of date, weekday, band."""
    parts = list(soup.stripped_strings)
    for i, part in enumerate(parts[:-2]):
        m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(20\d\d)", part)
        if m and parts[i + 1].endswith("day"):
            title = " ".join(parts[i + 2].split())
            if not re.fullmatch(r"(\d{1,2}/\d{1,2}/20\d\d|closed.*)", title, re.I):
                yield event(venue, title, infer_date(int(m[1]), int(m[2]), int(m[3])))


WIX_PAGES = {"ledge-amp": "https://www.theledgeamp.com/event-details/",
             "mortimers": "https://www.mortimerscalendar.com/event-details-registration/"}
_NOT_A_SHOW = re.compile(r"\b(trivia|comedy|bingo)\b", re.I)


def opendate(venue, soup):
    """Opendate venue pages: one card per show with a date line and a "Doors - Show" line."""
    out = []
    for a in soup.select('a.public-listing-text[href*="/e/"]'):
        lines = [p.get_text(" ", strip=True) for p in a.find_parent(class_="card-body").select("p.public-listing-date")]
        if not lines:
            continue
        date = datetime.strptime(lines[0], "%B %d, %Y").date()
        clock = re.search(r"Show:\s*(\d{1,2}:\d{2}\s*[AP]M)", " ".join(lines))
        time = datetime.strptime(clock[1].replace(" ", ""), "%I:%M%p").strftime("%H:%M") if clock else None
        if date >= show_day():
            out.append(event(venue, a.get_text(" ", strip=True), date.isoformat(), time, url=a["href"].split("?")[0]))
    return [e for e in out if e]


def wix_events(venue, soup):
    """Wix Events keeps its list as JSON in the page; dates are UTC. Undated items are skipped."""
    tag = soup.find("script", id="wix-warmup-data")
    stack, out = [json.loads(tag.string)] if tag and tag.string else [], []
    while stack:
        node = stack.pop()
        if isinstance(node, list):
            stack.extend(node)
        if not isinstance(node, dict):
            continue
        config = (node.get("scheduling") or {}).get("config") if isinstance(node.get("scheduling"), dict) else None
        if not config:
            stack.extend(node.values())
            continue
        if config.get("scheduleTbd") or not config.get("startDate"):
            continue
        start = datetime.fromisoformat(config["startDate"].replace("Z", "+00:00")).astimezone(PACIFIC)
        if start.date() < show_day():
            continue
        url = WIX_PAGES[venue.id] + node["slug"] if node.get("slug") else None
        if venue.id == "mortimers" and _NOT_A_SHOW.search(node.get("title") or ""):
            continue
        out.append(event(venue, node.get("title"), start.date().isoformat(), start.strftime("%H:%M"), url=url))
    return [e for e in out if e]


READERS = {**{v: first_avenue for v in FIRST_AVE}, "cabooze": cabooze, "cedar": cedar,
           "hook-and-ladder": hook_and_ladder, "icehouse": icehouse, "underground": underground,
           "grand-casino-arena": event_items, "target-center": event_items,
           "us-bank-stadium": event_items, "roy-wilkins": event_items, "berlin": berlin,
           "orpheum": hennepin, "pantages": hennepin, "green-room": green_room, "pillar-forum": pillar,
           "crooners": crooners, "state-fair-grandstand": state_fair, "ordway": ordway,
           "bunkers": bunkers,
           "white-squirrel": events_calendar, "metronome": events_calendar, "331-club": club_331,
           "mn-music-cafe": music_cafe, "ledge-amp": wix_events, "mortimers": wix_events, "uptown-vfw": opendate}


# Listings that need the page's own buttons: the filter to pick (if any) before "load more"
CLICK = {"grand-casino-arena": "Concerts", "target-center": "Concerts", "us-bank-stadium": None}


# Venues whose calendar is a public Google Calendar, read through Google's official API
GOOGLE_CALENDARS = {
    "driftwood": "N2JlNTYzYTQ1ZGY3ZDQ2MGIzZTAyN2Q3YTkwODYyYTNjM2U4NzIwYTEzNjE4Y2VlZTQ2ZjYyZGQ0MzgwODQyMEBncm91cC5jYWxlbmRhci5nb29nbGUuY29t",
    "merlins-rest": base64.b64encode(b"merlinsrestpubmn@gmail.com").decode(),
    "bunkers": base64.b64encode(b"js94epu90r2et31aopons1ifm8@group.calendar.google.com").decode(),
    "eagles-34": base64.b64encode(b"aerie34trustee@gmail.com").decode(),
}


# The Eagles calendar is also the club's booking sheet: leave out meetings, games and rentals
_CLUB_BUSINESS = re.compile(r"meeting|\bmtg\b|darts|karaoke|rental|open house|lunch|banquet|gathering|\bmrti\b|"
                            r"tiny tuesdays|club open|improv|bowling|production", re.I)


_PUB_NIGHTS = re.compile(r"brunch|quiz|kilt night|tasting|pie week|pub opens|rest day", re.I)


def google_events(venue, items: list[dict]) -> list[dict]:
    out = []
    for item in items:
        title = (item.get("summary") or "").strip()
        start = item.get("start", {})
        day, clock = start.get("date"), None
        if "dateTime" in start:
            when = datetime.fromisoformat(start["dateTime"].replace("Z", "+00:00")).astimezone(PACIFIC)
            day, clock = when.date().isoformat(), when.strftime("%H:%M")
        if venue.id == "driftwood":  # titles often lead with the hour: "7:00 Trio", "9/Band"
            hour = re.match(r"(\d{1,2})(?::(\d\d))?\s*(?:/|\s)\s*(?=\D)", title)
            if hour and 1 <= int(hour[1]) <= 11:
                clock, title = f"{int(hour[1]) + 12}:{hour[2] or '00'}", title[hour.end():].strip()
        title = " ".join(title.split())
        if venue.id == "eagles-34" and _CLUB_BUSINESS.search(title):
            continue
        if venue.id == "merlins-rest" and _PUB_NIGHTS.search(title):
            continue
        if item.get("status") != "cancelled" and "closed" not in title.lower() and title.lower() != "open":
            found = event(venue, title, day, clock)
            if found:
                out.append(found)
    return out


def keep(venue, events: list[dict]) -> list[dict]:
    if venue.id == "landmark-center":  # mostly talks and tours; keep the music
        return [e for e in events if re.search(r"concert|music|jazz|choir|chorus|orchestra|quartet|recital|sing", e["title"], re.I)]
    return events


def read(venue, html: str) -> list[dict]:
    found = READERS[venue.id](venue, BeautifulSoup(html, "html.parser"))
    return [e for e in found if e]


def _months_ahead(count: int) -> list[tuple[int, int]]:
    today = show_day()
    return [(today.year + (today.month - 1 + i) // 12, (today.month - 1 + i) % 12 + 1) for i in range(1, count + 1)]


def next_pages(venue, html: str) -> list[str]:
    if venue.id in FIRST_AVE:
        return [f"{venue.calendar_url}?start_date={y}{m:02d}01" for y, m in _months_ahead(6)]
    if venue.id == "white-squirrel":
        return [f"{venue.calendar_url}list/page/{n}/" for n in range(2, 7)]
    if venue.id == "metronome":
        return [f"{venue.calendar_url}list/page/{n}/" for n in range(2, 7)]
    if venue.id in ("orpheum", "pantages"):
        return [f"{venue.calendar_url}&page={n}" for n in (2, 3)]
    if venue.id == "dakota":
        return [f"{venue.calendar_url}{y}-{m:02d}/" for y, m in _months_ahead(3)]
    return []
