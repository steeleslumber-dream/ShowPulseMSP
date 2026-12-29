from app.scrapers import sites
from app.venues import VENUES_BY_ID


def test_first_avenue_keeps_only_that_room():
    item = ('<div class="show_list_item"><div class="date_container"><div class="month">Jan</div><div class="day">9</div></div>'
            '<div class="venue_name">{}</div><div class="show_name"><h4><a href="/event/x/">{}</a></h4></div></div>')
    html = item.format("Fine Line", "Band A") + item.format("Turf Club", "Band B")
    assert [e["title"] for e in sites.read(VENUES_BY_ID["turf-club"], html)] == ["Band B"]


def test_plain_text_list_skips_closed_nights():
    html = "<p><b>Tue, Jan 5</b> <i>-</i> <span>Twine</span></p><p><b>Wed, Jan 6</b> <i>-</i> <span>Closed Today</span></p>"
    assert [e["title"] for e in sites.read(VENUES_BY_ID["bunkers"], html)] == ["Twine"]


def test_google_calendar_items():
    items = [{"summary": "Blues Jam", "start": {"dateTime": "2027-01-06T02:00:00Z"}},
             {"summary": "CLOSED", "start": {"date": "2027-01-07"}}]
    found = sites.google_events(VENUES_BY_ID["driftwood"], items)
    assert [(e["date"], e["time"]) for e in found] == [("2027-01-05", "20:00")]


def test_long_listings_are_not_cut_off(tmp_path):
    from app.db import SQLiteRepo
    from app.pipeline import ingest
    repo = SQLiteRepo(f"{tmp_path}/t.db")
    ingest(repo, [sites.event(VENUES_BY_ID["driftwood"], f"Band {i}", "2027-01-05") for i in range(1200)], "website")
    assert len(repo.query("0000", None, [], [])) == 1200


def test_wix_events_skip_undated():
    html = """<script id="wix-warmup-data">{"a":{"events":[
      {"title":"Summer Band","slug":"summer-band","scheduling":{"config":{"startDate":"2027-07-11T00:00:00Z"}}},
      {"title":"Gift Card","scheduling":{"config":{"scheduleTbd":true}}}]}}</script>"""
    found = sites.read(VENUES_BY_ID["ledge-amp"], html)
    assert [(e["title"], e["date"], e["time"]) for e in found] == [("Summer Band", "2027-07-10", "19:00")]


def test_opendate_cards_and_mortimers_skips_trivia():
    card = """<div class="card-body"><p><a class="public-listing-text" href="https://app.opendate.io/e/x-1?t=1"><strong>The Band</strong></a></p>
      <p class="public-listing-date">January 15, 2099</p><p class="public-listing-date">Doors: 7:00 PM - Show: 8:30 PM</p></div>"""
    [e] = sites.read(VENUES_BY_ID["uptown-vfw"], card)
    assert (e["title"], e["date"], e["time"], e["source_url"]) == ("The Band", "2099-01-15", "20:30", "https://app.opendate.io/e/x-1")
    wix = """<script id="wix-warmup-data">[{"title":"TUESDAY TRIVIA MAFIA","scheduling":{"config":{"startDate":"2099-07-11T00:00:00Z"}}},
      {"title":"DJ Night","slug":"dj","scheduling":{"config":{"startDate":"2099-07-12T00:00:00Z"}}}]</script>"""
    assert [e["title"] for e in sites.read(VENUES_BY_ID["mortimers"], wix)] == ["DJ Night"]
