"""realingo.cz — aggregator of many RKs. SSR __NEXT_DATA__ JSON, Jihlava + radius.

Big inventory (covers many individual realitní kanceláře). List JSON has
price/area/locality/image but NOT energy/terrace/parking (detail-only — skipped).
Images hotlink. ponytail: radius search (~15 km) ≈ okres Jihlava; slightly
overspills, so we post-filter out obviously-foreign towns isn't worth it — keep
all within radius (still "Jihlava a okolí").
"""
import json, re
from ._util import http, listing

BASES = {"byt": "https://www.realingo.cz/prodej_byty/Jihlava/15_tol/",
         "dum": "https://www.realingo.cz/prodej_domy/Jihlava/15_tol/"}
PROPERTY = {"FLAT": "byt", "HOUSE": "dum"}
RE_NEXT = re.compile(r'__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


def _page(cat, url):
    m = RE_NEXT.search(http(url))
    if not m:       # blocked / layout change — fail loudly, don't look like "no listings"
        raise RuntimeError(f"realingo: no __NEXT_DATA__ on {url}")
    data = json.loads(m.group(1))
    rows = (data.get("props", {}).get("pageProps", {}).get("store", {})
            .get("offer", {}).get("list", {}).get("data", [])) or []
    out = []
    for o in rows:
        loc = o.get("location", {}) or {}
        addr = loc.get("address")
        photos = o.get("photos", {}) or {}
        main = photos.get("main")
        out.append(listing(
            source="realingo", ext_id=str(o.get("id")),
            category=PROPERTY.get(o.get("property"), cat),
            name=addr, usable_area=(o.get("area", {}) or {}).get("main"),
            price_czk=(o.get("price", {}) or {}).get("total"),
            city=addr.split(",")[-1].strip() if addr else None,
            image=f"https://www.realingo.cz/static/images/{main}.jpg" if main else None,
            url="https://www.realingo.cz" + (o.get("url") or ""),
        ))
    return out


def fetch(fresh=()):
    # SSR returns first 40/query; that covers the closest listings. ponytail:
    # one page per category — pagination beyond 40 needs their graphql, YAGNI now.
    for cat, base in BASES.items():
        yield from _page(cat, base)
