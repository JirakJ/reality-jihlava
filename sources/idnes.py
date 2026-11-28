"""reality.idnes.cz — HTML scrape, okres Jihlava (/s/prodej/{byty,domy}/okres-jihlava/).

List page has price/area/locality/image but NOT energy/terrace/parking (those
are detail-page only — skipped to keep the crawl fast). Images hotlink freely.
"""
import html, re, time
from ._util import http, area_from_name, to_int_price, listing

BASES = {"byt": "https://reality.idnes.cz/s/prodej/byty/okres-jihlava/",
         "dum": "https://reality.idnes.cz/s/prodej/domy/okres-jihlava/"}

PACE = 1.0      # seconds between list pages; faster paging gets connections reset

RE_ARTICLE = re.compile(r"<article>.*?</article>", re.S)
RE_URL = re.compile(r'href="(https://reality\.idnes\.cz/detail/[^"]+)"')
RE_TITLE = re.compile(r'<h2 class="c-products__title">(.*?)</h2>', re.S)
RE_LOCAL = re.compile(r'<p class="c-products__info">\s*(.*?)\s*</p>', re.S)
RE_PRICE = re.compile(r'<p class="c-products__price">.*?<strong>(.*?)</strong>', re.S)
RE_IMG = re.compile(r'data-src="([^"]+)"')
RE_ID = re.compile(r"/detail/[^/]+/[^/]+/[^/]+/([0-9a-f]{16,})/?")
RE_TAGS = re.compile(r"<[^>]+>")


def _text(s):
    t = html.unescape(RE_TAGS.sub("", s or "")).replace("\xa0", " ")
    return re.sub(r"\s+", " ", t).strip()


def _town(loc):
    """'Pojmannova, Polná, okres Jihlava' -> ('Polná', None); the town is the
    last segment before 'okres …', not the street (first segment)."""
    parts = [p.strip() for p in (loc or "").split(",")
             if p.strip() and not p.strip().lower().startswith("okres")]
    town = parts[-1] if parts else None
    if town and " - " in town:                  # 'Brtnice - Dolní Smrčné'
        c, part = town.split(" - ", 1)
        return c.strip(), part.strip()
    return town, None


def _page(cat, url):
    out = []
    htmltext = http(url, retries=5, backoff=3)   # resets under load; wait it out
    for block in RE_ARTICLE.findall(htmltext):
        m = RE_URL.search(block)
        if not m:                       # ad block, no detail link
            continue
        detail = m.group(1)
        idm = RE_ID.search(detail)
        title = _text(RE_TITLE.search(block).group(1)) if RE_TITLE.search(block) else None
        price = _text(RE_PRICE.search(block).group(1)) if RE_PRICE.search(block) else None
        loc = _text(RE_LOCAL.search(block).group(1)) if RE_LOCAL.search(block) else ""
        img = RE_IMG.search(block).group(1) if RE_IMG.search(block) else None
        city, citypart = _town(loc)
        out.append(listing(
            source="idnes", ext_id=idm.group(1) if idm else detail,
            category=cat, name=title, usable_area=area_from_name(title),
            price_czk=to_int_price(price), city=city, citypart=citypart,
            image=img, url=detail,
        ))
    has_next = 'paging__item next' in htmltext
    return out, has_next


def fetch(fresh=()):
    # A failed page raises instead of ending the crawl early: scrape.py keeps the
    # rows yielded so far but must not treat the rest of the source as withdrawn.
    for cat, base in BASES.items():
        for page in range(1, 21):       # hard cap, okres has ~5-6 pages
            rows, has_next = _page(cat, f"{base}?page={page}")
            if page == 1 and not rows:
                raise RuntimeError(f"idnes: no listings on the first page ({cat})")
            yield from rows
            if not rows or not has_next:
                break
            time.sleep(PACE)
