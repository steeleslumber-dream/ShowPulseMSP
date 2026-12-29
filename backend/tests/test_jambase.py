import jambase
from app.venues import VENUES_BY_ID


def item(**extra):
    return {"@type": "Concert", "name": "Band at Varsity Theatre", "startDate": "2027-01-08T20:00:00",
            "location": {"identifier": "jambase:64409", "name": "Varsity Theatre"}, "url": "https://j/show",
            "offers": [{"category": "ticketingLinkPrimary", "url": "https://t/x?utm=1"}],
            "performer": [{"name": "Band", "genre": ["jazz"], "x-isHeadliner": True}], **extra}


def test_row_keeps_ticket_link_and_drops_venue_suffix():
    row = jambase.to_row(item())
    assert (row["venue_id"], row["title"], row["time"], row["genre"]) == ("varsity", "Band", "20:00", "Jazz & Blues")
    assert row["source_url"] == "https://t/x?utm=1"


def test_cancelled_skipped_and_merge_has_no_duplicates():
    assert jambase.to_row(item(eventStatus="cancelled")) is None
    data = {"events": []}
    jambase.merge(data, [jambase.to_row(item()), jambase.to_row(item())])
    assert len(data["events"]) == 1
    assert set(jambase.VENUE_IDS.values()) <= set(VENUES_BY_ID)
