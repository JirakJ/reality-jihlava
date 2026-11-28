"""remax-czech.cz — RE/MAX franchise offices, okres Jihlava (…/vysocina/jihlava/).

The list page carries title (with area), price, photo and the energy class, so
no detail calls are needed; terrace/parking stay unknown.
"""
import html, re, time
from ._util import http, area_from_name, to_int_price, listing
from ._okres import in_okres, split_city
from ._rk import PACE, text

ROOT = "https://www.remax-czech.cz"
BASES = {"byt": ROOT + "/reality/byty/prodej/vysocina/jihlava/",
         "dum": ROOT + "/reality/domy-a-vily/prodej/vysocina/jihlava/"}

RE_ITEM = re.compile(
    r'data-img="([^"]*)"\s*data-price="([^"]*)"\s*data-title="([^"]*)"\s*'
    r'data-url="(/reality/detail/(\d+)/[^"]*)"(.*?)(?=data-display-address=|\Z)', re.S)
RE_ENERGY = re.compile(r"energy-efficiency-list--([a-g])\b")
RE_PRICE = re.compile(r"([\d\s\xa0]+)Kč")


def _page(cat, url):
    page = http(url)
    out = []
    for img, price, title, path, ext_id, rest in RE_ITEM.findall(page):
        name = text(title)
        city, citypart = split_city(name.rsplit(",", 1)[-1]) if "," in name else (None, None)
        if not in_okres(city):          # the page also promotes offers from elsewhere
            continue
        pm = RE_PRICE.search(html.unescape(price))
        en = RE_ENERGY.search(rest)
        out.append(listing(
            source="remax", ext_id=ext_id, category=cat, name=name,
            usable_area=area_from_name(name), price_czk=to_int_price(pm.group(1)) if pm else None,
            city=city, citypart=citypart, energy=en.group(1).upper() if en else None,
            image=img or None, url=ROOT + path,
        ))
    return out, page


def fetch(fresh=()):
    for cat, base in BASES.items():
        for n in range(1, 21):          # hard cap, the okres has 1-2 pages per category
            rows, page = _page(cat, base + (f"?stranka={n}" if n > 1 else ""))
            if n == 1 and "data-title=" not in page:
                raise RuntimeError(f"remax: no listings on the first page ({cat})")
            yield from rows
            if f'href="?stranka={n + 1}"' not in page:
                break
            time.sleep(PACE)
