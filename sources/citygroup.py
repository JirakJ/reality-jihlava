"""citygroup.cz — Jihlava agency. HTML list filtered to okres Jihlava by the
site itself; area/energy/terrace/parking come from the detail page (once a day).
"""
import re, time
from urllib.parse import urljoin
from ._util import http, to_int_price, listing
from ._okres import split_city
from ._rk import PACE, enrich, first, text

ROOT = "https://www.citygroup.cz"
LIST = ROOT + "/nemovitosti-jihlava?from={}"      # 10 per page
STEP = 10

RE_HEAD = re.compile(r'<h2><a href="([^"]+)">(.*?)</a></h2>', re.S)
RE_IMG = re.compile(r'<img src="(/editor/image/[^"]+)"')
RE_LOC = re.compile(r'class="location">Lokalita:(.*?)</li>', re.S)
RE_CAT = re.compile(r'class="category">Zařazení:(.*?)</li>', re.S)
RE_NO = re.compile(r"Číslo:(?:&nbsp;|\s)*(\d+)")
RE_PRICE = re.compile(r'class="price">.*?<strong>(.*?)</strong>\s*\((.*?)\)', re.S)


def _category(label):
    low = label.lower()
    if low.startswith("byty"):
        return "byt"
    if "rodinné domy" in low:
        return "dum"
    return None                         # chaty, pozemky, nájemní domy, komerce


def _rows(page):
    for block in page.split('<div class="box ')[1:]:
        head = RE_HEAD.search(block)
        cat = _category(text(first(RE_CAT, block) or ""))
        if not head or not cat:
            continue
        url, name = urljoin(ROOT, head.group(1)), text(head.group(2))
        price = RE_PRICE.search(block)
        if price and "nemovitost" not in price.group(2):        # '(za měsíc)' = rental
            continue
        if not price and re.search(r"pron[aá]j", url + name, re.I):
            continue
        city, citypart = split_city(text(first(RE_LOC, block) or ""))
        img = first(RE_IMG, block)
        yield listing(
            source="citygroup", ext_id=first(RE_NO, block) or url.rsplit("/", 1)[-1],
            category=cat, name=name,
            price_czk=to_int_price(text(price.group(1))) if price else None,
            city=city, citypart=citypart, image=ROOT + img if img else None, url=url,
        )


def fetch(fresh=()):
    for n in range(30):                 # hard cap, the okres has ~5 pages
        page = http(LIST.format(n * STEP))
        if n == 0 and '<div class="box ' not in page:
            raise RuntimeError("citygroup: no listings on the first page")
        for row in _rows(page):
            yield enrich(row, fresh)
        if f"from={(n + 1) * STEP}" not in page:
            break
        time.sleep(PACE)
