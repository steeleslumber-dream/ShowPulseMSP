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
