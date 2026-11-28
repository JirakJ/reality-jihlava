"""bezrealitky.cz — GraphQL API, okres Jihlava (regionOsmIds R441185).

Owner + RK listings sreality misses. Full data (energy/terrace/parking) AND
open, hotlinkable images.
"""
from ._util import post_json, listing

URL = "https://api.bezrealitky.cz/graphql/"
HEADERS = {"Origin": "https://www.bezrealitky.cz", "Referer": "https://www.bezrealitky.cz/"}
REGION = "R441185"  # okres Jihlava (osmId 441185, relation)
ESTATE = {"BYT": "byt", "DUM": "dum"}

QUERY = """query L($p:[ID],$o:Int){listAdverts(offerType:[PRODEJ],estateType:[BYT,DUM],
regionOsmIds:$p,limit:50,offset:$o,order:TIMEORDER_DESC){totalCount list{
id uri title price surface penb terraceSurface parking garage estateType
city(locale:CS) cityDistrict(locale:CS) mainImage{url(filter:RECORD_MAIN)}}}}"""


def fetch(fresh=()):
    offset = 0
    while True:
        d = post_json(URL, {"query": QUERY, "variables": {"p": [REGION], "o": offset}},
                      headers=HEADERS)
        block = d.get("data", {}).get("listAdverts", {})
        rows = block.get("list", []) or []
        for r in rows:
            penb = r.get("penb")
            energy = penb if penb in list("ABCDEFG") else None
            img = (r.get("mainImage") or {}).get("url")
            yield listing(
                source="bezrealitky", ext_id=str(r["id"]),
                category=ESTATE.get(r.get("estateType"), "byt"),
                name=r.get("title"), usable_area=r.get("surface"),
                price_czk=r.get("price"),
                city=r.get("city"), citypart=r.get("cityDistrict"),
                energy=energy,
                terrace=1 if r.get("terraceSurface") else 0,
                parking=1 if (r.get("parking") or r.get("garage")) else 0,
                image=img,
                url=f"https://www.bezrealitky.cz/nemovitosti-byty-domy/{r.get('uri')}",
            )
        offset += len(rows)
        if not rows or offset >= block.get("totalCount", 0):
            break
