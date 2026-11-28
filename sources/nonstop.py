"""nonstopreality.cz — 1. Nonstop Reality, Jihlava. HTML cards per category; the
site covers all of Vysočina, so rows are filtered to obce of okres Jihlava.
Area/energy/terrace/parking come from the detail page (once a day).
"""
import re
from ._util import http, area_from_name, to_int_price, listing
from ._okres import in_okres, split_city
from ._rk import enrich, first, text

ROOT = "https://www.nonstopreality.cz"
BASES = {"byt": ROOT + "/nemovitosti/prodej/byty", "dum": ROOT + "/nemovitosti/prodej/domy"}

RE_CARD = re.compile(r'<a href="(/detail/[^"]+/(\d+)\.htm)" class="card\b.*?</a>', re.S)
RE_IMG = re.compile(r'<img src="(/softreal/img/uploads/[^"]+)"')
RE_TITLE = re.compile(r"<h4[^>]*>(.*?)<span", re.S)
RE_PLACE = re.compile(r"<h4[^>]*>.*?<span[^>]*>(.*?)</span>", re.S)
RE_PRICE = re.compile(r'<div class="text-nowrap">(.*?)</div>', re.S)


def _rows(cat, page):
    for m in RE_CARD.finditer(page):
        card = m.group(0)
        name = text(first(RE_TITLE, card) or "")
        place = text(first(RE_PLACE, card) or "").split("(")[0]     # 'Jihlava (Jihlava)'
        city, citypart = split_city(place)
        if not in_okres(city):
            continue
        price = text(first(RE_PRICE, card) or "")
        img = first(RE_IMG, card)
        yield listing(
            source="nonstop", ext_id=m.group(2), category=cat, name=name,
            usable_area=area_from_name(name) if "m²" in name or "m2" in name else None,
            price_czk=to_int_price(price) if "Kč" in price else None,     # else 'REZERVOVÁNO'
            city=city, citypart=citypart, image=ROOT + img if img else None,
            url=ROOT + m.group(1),
        )


def fetch(fresh=()):
    for cat, base in BASES.items():
        page = http(base)
        if "card-link" not in page and "nemovitosti/prodej" not in page:
            raise RuntimeError(f"nonstop: unexpected list page ({cat})")
        for row in _rows(cat, page):
            yield enrich(row, fresh)
