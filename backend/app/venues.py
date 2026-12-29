"""The 52 tracked venues. `aliases` map scraper/social spellings onto one id.
`calendar_url` is where the scraper looks; check each one on first run (see README)."""
import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Venue:
    id: str
    name: str
    calendar_url: str
    aliases: tuple[str, ...] = ()


VENUES: tuple[Venue, ...] = (
    Venue('mortimers', "Mortimer's", 'https://www.mortimerscalendar.com/', ('mortimers',)),
    Venue('uptown-vfw', 'Uptown VFW', 'https://app.opendate.io/c/uptown-vfw-681', ('james ballentine vfw', 'vfw post 246')),
    Venue('mystic-lake', 'Mystic Lake Amphitheater', 'https://www.mysticlakeamp.com/shows', ('mystic lake',)),
    Venue('ledge-amp', 'The Ledge Amphitheater', 'https://www.theledgeamp.com/ledgeevents', ('the ledge', 'ledge amphitheater')),
    Venue('target-center', 'Target Center', 'https://www.targetcenter.com/events', ()),
    Venue('us-bank-stadium', 'U.S. Bank Stadium', 'https://www.usbankstadium.com/events', ('us bank stadium',)),
    Venue('eagles-34', 'Eagles 34', 'https://www.eagles34.org/events-entertainment.html', ('eagles', 'eagles club 34')),
    Venue('armory', 'The Armory', 'https://first-avenue.com/shows/', ('armory',)),
    Venue('orpheum', 'Orpheum Theatre', 'https://hennepinarts.org/events?refinementList%5Bgenre%5D%5B0%5D=Concert', ('orpheum theater', 'orpheum')),
    Venue('fillmore', 'The Fillmore Minneapolis', 'https://www.fillmoreminneapolis.com/shows', ('fillmore',)),
    Venue('first-avenue', 'First Avenue (Mainroom)', 'https://first-avenue.com/shows/', ('first avenue', 'first ave', 'mainroom')),
    Venue('orchestra-hall', 'Orchestra Hall', 'https://www.minnesotaorchestra.org/tickets/calendar', ('minnesota orchestra',)),
    Venue('pantages', 'Pantages Theatre', 'https://hennepinarts.org/events?refinementList%5Bgenre%5D%5B0%5D=Concert', ('pantages theater',)),
    Venue('cabooze', 'The Cabooze', 'https://www.cabooze.com/', ('cabooze',)),
    Venue('fine-line', 'Fine Line', 'https://first-avenue.com/shows/', ('fine line music cafe',)),
    Venue('cedar', 'The Cedar Cultural Center', 'https://www.thecedar.org/events', ('the cedar', 'cedar cultural center')),
    Venue('varsity', 'Varsity Theater', 'https://www.varsitytheater.com/shows', ('varsity theatre',)),
    Venue('hook-and-ladder', 'Hook & Ladder Theater', 'https://thehookmpls.com/events/', ('hook and ladder', 'hook & ladder')),
    Venue('green-room', 'Green Room', 'https://shows.greenroommn.com/shows/', ('the green room',)),
    Venue('dakota', 'Dakota Jazz Club', 'https://www.dakotacooks.com/events/', ('dakota',)),
    Venue('icehouse', 'Icehouse', 'https://icehouse.turntabletickets.com/', ('icehouse mpls',)),
    Venue('7th-st-entry', '7th St Entry', 'https://first-avenue.com/shows/', ('7th street entry', 'the entry')),
    Venue('underground', 'Underground Music Venue', 'https://www.undergroundmusicvenue.com/', ('underground music cafe',)),
    Venue('331-club', '331 Club', 'https://331club.com/', ('331',)),
    Venue('sisyphus', 'Sisyphus Brewing', 'https://www.sisyphusbrewing.com/', ('sisyphus',)),
    Venue('grand-casino-arena', 'Grand Casino Arena', 'https://www.grandcasinoarena.com/events', ('xcel energy center',)),
    Venue('state-fair-grandstand', 'Minnesota State Fair Grandstand', 'https://www.mnstatefair.org/grandstand/', ('grandstand',)),
    Venue('roy-wilkins', 'Roy Wilkins Auditorium', 'https://www.rivercentre.org/events', ('roy wilkins',)),
    Venue('palace', 'Palace Theatre', 'https://first-avenue.com/shows/', ('palace theater',)),
    Venue('ordway', 'Ordway Music Theatre', 'https://ordway.org/events/', ('ordway', 'ordway center')),
    Venue('oshaughnessy', "The O'Shaughnessy", 'https://oshag.stkate.edu/', ("o'shaughnessy",)),
    Venue('fitzgerald', 'Fitzgerald Theater', 'https://first-avenue.com/shows/', ('the fitzgerald theater',)),
    Venue('turf-club', 'Turf Club', 'https://first-avenue.com/shows/', ('the turf club',)),
    Venue('amsterdam', 'Amsterdam Bar & Hall', 'https://first-avenue.com/shows/', ('amsterdam',)),
    Venue('mn-music-cafe', 'Minnesota Music Cafe', 'http://www.minnesotamusiccafe.com/home/calendar', ('mn music cafe',)),
    Venue('white-squirrel', 'White Squirrel Bar', 'https://whitesquirrelbar.com/calendar/', ('white squirrel',)),
    Venue('metronome', 'MetroNOME Brewery', 'https://metronomebrewery.com/live-music/', ('metronome brewing',)),
    Venue('meritage', 'Meritage Underground: The Pearl & Salon', 'https://www.meritage-stpaul.com/', ('meritage underground', 'the pearl')),
    Venue('landmark-center', 'Landmark Center', 'https://www.landmarkcenter.org/events/', ()),
    Venue('crooners', 'Crooners Supper Club', 'https://www.croonersmn.com/calendar/', ('crooners',)),
    Venue('cloudland', 'Cloudland', 'https://www.cloudlandtheater.com/', ('cloudland theater',)),
    Venue('zhora-darling', 'Zhora Darling', 'https://www.zhoradarling.com/', ()),
    Venue('pillar-forum', 'Pillar Forum', 'https://www.pilllar.com/pages/events', ('pilllar forum',)),
    Venue('driftwood', 'Driftwood Char Bar', 'https://www.driftwoodcharbar.com/', ('driftwood',)),
    Venue('memory-lanes', 'Memory Lanes', 'https://www.memorylanesmpls.com/', ()),
    Venue('bunkers', "Bunker's Music Bar & Grill", 'https://www.bunkersmusic.com/calendar', ('bunkers',)),
    Venue('berlin', 'Berlin', 'https://www.berlinmpls.com/', ('berlin mpls',)),
    Venue('merlins-rest', "Merlin's Rest Pub", 'https://www.merlinsrest.com/minneapolis-longfellow-merlins-rest-pub-events', ('merlins rest',)),
    Venue('skyway-theatre', 'Skyway Theatre', 'https://skywaytheatre.com/', ('skyway theater', 'skyway')),
    Venue('the-loft', 'The Loft (at Skyway Theatre)', 'https://skywaytheatre.com/', ('the loft',)),
    Venue('caydence', 'Caydence Records & Coffee', 'https://www.caydencemn.com/events', ('caydence',)),
    Venue('clown-lounge', 'Clown Lounge (at Turf Club)', 'https://first-avenue.com/shows/', ('clown lounge',)),
)

VENUES_BY_ID = {v.id: v for v in VENUES}


def _key(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", text.lower().replace("&", "and"))


_LOOKUP = {_key(n): v for v in VENUES for n in (v.id, v.name, *v.aliases)}


def resolve_venue(name: str | None) -> Venue | None:
    """Exact match on a normalized name/alias. No fuzzy matching: a wrong venue is worse than a rejected event."""
    if not name:
        return None
    return _LOOKUP.get(_key(name))
