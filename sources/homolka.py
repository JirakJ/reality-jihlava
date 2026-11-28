"""reality-homolka.cz — Reality Homolka, Jihlava. One HTML list of sale offers
(sold ones stay on the page, flagged); rows are filtered to obce of okres
Jihlava. Energy/terrace/parking come from the detail page (once a day).
"""
import re
from ._util import http, to_int_price, listing
from ._okres import in_okres, split_city
from ._rk import enrich, first, number, text

ROOT = "https://reality-homolka.cz"
LIST = ROOT + "/nabidka/prodej"

RE_CARD = re.compile(r'<article class="nem-karta nem-karta--(\w+)[^"]*">(.*?)</article>', re.S)
RE_KIND = re.compile(r'nem-karta__druh">(.*?)</span>', re.S)
RE_HEAD = re.compile(r'nem-karta__nazev"><a href="(/[^"]+)">(.*?)</a>', re.S)
RE_PLACE = re.compile(r'nem-karta__lokalita">(.*?)</p>', re.S)
RE_AREA = re.compile(r'nem-karta__plocha">(.*?)</li>', re.S)
RE_PRICE = re.compile(r'nem-karta__cena">\s*<strong>(.*?)</strong>', re.S)
RE_IMG = re.compile(r'<img src="(/data/nemovitosti/[^"]+)"')


def _category(kind):
    low = kind.lower()
    if low.startswith("byt"):
        return "byt"
    if low.startswith("rodinný dům"):
        return "dum"
    return None                         # garáže, pozemky, komerce


def _rows(page):
    for state, card in RE_CARD.findall(page):
        head = RE_HEAD.search(card)
        cat = _category(text(first(RE_KIND, card) or ""))
        if state == "prodano" or not head or not cat:
            continue
        city, citypart = split_city(text(first(RE_PLACE, card) or ""))
        if not in_okres(city):
            continue
        price = text(first(RE_PRICE, card) or "")
        img = first(RE_IMG, card)
        yield listing(
            source="homolka", ext_id=head.group(1).strip("/"), category=cat,
            name=text(head.group(2)), usable_area=number(text(first(RE_AREA, card) or "")),
            price_czk=to_int_price(price) if "Kč" in price else None,
            city=city, citypart=citypart, image=ROOT + img if img else None,
            url=ROOT + head.group(1),
        )


def fetch(fresh=()):
    page = http(LIST)
    if "nem-karta" not in page:
        raise RuntimeError("homolka: no listings on the list page")
    for row in _rows(page):
        yield enrich(row, fresh)
