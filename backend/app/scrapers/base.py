"""Scraper adapters. Each returns a list of EventIn-shaped dicts for one venue.

Order tried: the venue's reader in sites.py, or schema.org JSON-LD (both free) -> LLM reading the page
text, only if those find nothing and ANTHROPIC_API_KEY is set.
"""
import base64
import json
import os
import re
from datetime import datetime, timedelta
from urllib.parse import quote, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from ..config import PACIFIC
from ..llm import parse_social_post
from ..venues import Venue
from . import sites

USER_AGENT = "MSPShowPulse/1.0 (personal show calendar)"


def fetch(url: str, render: bool = False) -> str:
    parts = urlsplit(url)
    headers = {"User-Agent": USER_AGENT}
    with httpx.Client(headers=headers, follow_redirects=True, timeout=30) as client:
        robots = client.get(f"{parts.scheme}://{parts.netloc}/robots.txt")
        if robots.status_code == 200:
            rules = RobotFileParser()
            rules.parse(robots.text.splitlines())
            if not rules.can_fetch(USER_AGENT, url):
                raise PermissionError(f"robots.txt disallows {url}")
        if not render:
            response = client.get(url)
            response.raise_for_status()
            return response.text
    from playwright.sync_api import sync_playwright  # optional: for JavaScript-built calendars
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(user_agent=USER_AGENT)
        page.goto(url, wait_until="networkidle", timeout=45000)
        html = page.content()
        browser.close()
    return html


def _walk(node):
    if isinstance(node, list):
        for item in node:
            yield from _walk(item)
    elif isinstance(node, dict):
        yield node
        for value in node.values():
            if isinstance(value, (list, dict)):
                yield from _walk(value)


def _price(offers) -> str | None:
    prices = set()
    for o in _walk(offers or []):
        for key in ("price", "lowPrice", "highPrice"):
            try:
                prices.add(float(o[key]))
            except (KeyError, TypeError, ValueError):
                pass
    if not prices:
        return None
    fmt = lambda p: "Free" if p == 0 else f"${p:g}" if p == int(p) else f"${p:.2f}"
    low, high = min(prices), max(prices)
    return fmt(low) if low == high else f"{fmt(low)}–{fmt(high)}"


def parse_jsonld(venue: Venue, html: str) -> list[dict]:
    out = []
    for tag in BeautifulSoup(html, "html.parser").find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except json.JSONDecodeError:
            continue
        for node in _walk(data):
            kinds = node.get("@type", [])
            kinds = kinds if isinstance(kinds, list) else [kinds]
            if not any(str(k).endswith("Event") or k == "Festival" for k in kinds):
                continue
            if any(k in ("ComedyEvent", "ScreeningEvent") for k in kinds):
                continue
            if str(node.get("eventStatus", "")).endswith(("Cancelled", "Postponed")):
                continue
            start, name = str(node.get("startDate", "")), node.get("name")
            if not name or not re.match(r"\d{4}-\d{2}-\d{2}", start):
                continue
            time = None
            if "T" in start:
                try:
                    dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
                except ValueError:
                    continue
                if dt.tzinfo:
                    dt = dt.astimezone(PACIFIC)
                start, time = dt.date().isoformat(), dt.strftime("%H:%M")
            age = node.get("typicalAgeRange")
            out.append({
                "venue": venue.name, "title": BeautifulSoup(str(name), "html.parser").get_text(), "date": start[:10],
                "time": time, "price": _price(node.get("offers")), "age_limit": str(age) if age else None,
                "event_type": "art" if "ExhibitionEvent" in kinds or "VisualArtsEvent" in kinds else "music",
                "source_url": urljoin(venue.calendar_url, str(node.get("url") or "")),
            })
    return out


def parse_with_llm(venue: Venue, html: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "svg"]):
        tag.decompose()
    lines = soup.get_text("\n", strip=True)
    events = []
    for offset in range(0, min(len(lines), 60000), 15000):
        events += parse_social_post(lines[offset:offset + 15500], [], venue.calendar_url, account=venue.name)
    return events


def browse(url: str, pick: str | None) -> str:
    """Use a listing page's own controls: choose a category, then "load more" until it runs out."""
    fetch(url)  # raises if robots.txt or the server says no
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(user_agent=USER_AGENT)
        page.goto(url, wait_until="networkidle", timeout=45000)
        if pick:
            page.locator(".category-dropdown button.select").first.click(timeout=10000)
            page.locator(".event_filter_item", has_text=re.compile(rf"^\s*{pick}\s*$")).first.click(timeout=10000)
            page.wait_for_timeout(4000)
        for _ in range(12):
            more, before = page.locator("#loadMoreEvents"), page.locator(".eventItem").count()
            if not more.count() or not more.first.is_visible():
                break
            more.first.click(timeout=5000)
            page.wait_for_timeout(3000)
            if page.locator(".eventItem").count() == before:
                break
        html = page.content()
        browser.close()
    return html


_PAGES: dict[tuple[str, bool], str] = {}  # one run: several venues share one calendar


def _cached(url: str, render: bool = False) -> str:
    if (url, render) not in _PAGES:
        _PAGES[url, render] = fetch(url, render)
    return _PAGES[url, render]


def google_calendar(calendar_id: str) -> list[dict]:
    """The next six months of a public Google Calendar, repeats expanded. Needs a free API key."""
    key = os.getenv("GOOGLE_API_KEY")
    if not key:
        raise PermissionError("GOOGLE_API_KEY is not set")
    now = datetime.now(PACIFIC)
    params = {"singleEvents": "true", "orderBy": "startTime", "maxResults": 250,
              "timeMin": now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat(),
              "timeMax": (now + timedelta(days=180)).isoformat()}
    response = httpx.get(f"https://www.googleapis.com/calendar/v3/calendars/{quote(calendar_id)}/events",
                         params=params, headers={"X-goog-api-key": key, "User-Agent": USER_AGENT}, timeout=30)
    response.raise_for_status()  # the key travels in a header, so it never appears in error messages
    return response.json().get("items", [])


def scrape(venue: Venue, render: bool = False, use_llm: bool = True) -> list[dict]:
    if venue.id in sites.GOOGLE_CALENDARS:
        calendar_id = base64.b64decode(sites.GOOGLE_CALENDARS[venue.id]).decode()
        return sites.google_events(venue, google_calendar(calendar_id))
    if venue.id in sites.CLICK:
        html = browse(venue.calendar_url, sites.CLICK[venue.id])
    else:
        html = _cached(venue.calendar_url, render)
    parse = sites.read if venue.id in sites.READERS else parse_jsonld
    events = parse(venue, html)
    for url in sites.next_pages(venue, html):
        try:
            events += parse(venue, _cached(url, render))
        except (httpx.HTTPError, PermissionError):
            continue  # keep what the other pages gave
    events = sites.keep(venue, events)
    if not events and use_llm:  # site changed, or no reader: optional paid fallback
        events = parse_with_llm(venue, html)
    return events
