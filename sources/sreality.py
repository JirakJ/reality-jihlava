"""sreality.cz — JSON API, okres Jihlava (locality_district_id=67).

Has the richest per-listing data (energy/terrace/parking via detail endpoint).
IMAGES: sreality's sdn CDN rejects the raw image URL (401) and arbitrary resize
params (400) — it only serves a whitelisted set of `fl` transform presets.
Appending FL (gravity 3 + sharpen) yields a real, hotlinkable photo. Discovered
by intercepting the URLs the homepage browser actually requests.
"""
import re, time, unicodedata, urllib.error
from ._util import get_json, area_from_name, listing

DISTRICT = 67
API = "https://www.sreality.cz/api/v1/estates"
CATS = {1: "byt", 2: "dum"}
PACE = 0.35
# whitelisted sdn transform preset that the CDN actually serves (others 400)
FL = "?fl=res,800,600,3|shr,,20|webp,60"


def _image(r):
    imgs = r.get("advert_images") or []
    return ("https:" + imgs[0] + FL) if imgs and imgs[0].startswith("//") else None


def _ascii(s):
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def _slug(s):                                   # locality: a-z0-9 -> dashes
    return re.sub(r"[^a-z0-9]+", "-", _ascii(s)).strip("-")


def _subslug(s):                                # subtype: keep '+' (dispositions),
    s = _ascii(s).split("/")[0].strip()         # take first token ('pamatka / jine' -> 'pamatka')
    return re.sub(r"[^a-z0-9+]+", "-", s).strip("-")


def _url(cat_cb, hid, r):
    """Canonical sreality URL. A bare /x/x/ slug 404s on a cold load (after the
    Seznam consent redirect); the real {subtype}/{locality} slug works."""
    kind = "byt" if cat_cb == 1 else "dum"
    sub = _subslug((r.get("category_sub_cb") or {}).get("name")) or ("rodinny" if cat_cb == 2 else "x")
    loc = r.get("locality", {})
    locslug = "-".join(p for p in (_slug(loc.get("city")), _slug(loc.get("citypart"))) if p) or "x"
    return f"https://www.sreality.cz/detail/prodej/{kind}/{sub}/{locslug}/{hid}"


def _cb_name(v):
    return v.get("name") if isinstance(v, dict) else (v or None)


def _energy(detail):
    m = re.search(r"\b([A-G])\b", _cb_name(detail.get("energy_efficiency_rating_cb")) or "")
    return m.group(1) if m else None


class _Skip(Exception):
    """Detail call not needed for this listing."""


def _list(cat):
    offset, limit = 0, 100
    while True:
        url = (f"{API}/search?category_main_cb={cat}&category_type_cb=1"
               f"&locality_district_id={DISTRICT}&per_page={limit}&offset={offset}")
        data = get_json(url)
        results = data.get("results", [])
        yield from results
        total = data.get("pagination", {}).get("total", 0)
        offset += len(results)
        if not results or offset >= total:
            break
        time.sleep(0.2)


def fetch(fresh=()):
    """`fresh` = ext_ids already enriched today: their detail call is skipped and
    the detail-only fields stay None, so scrape.py keeps the stored values."""
    for cat_cb, cat in CATS.items():
        for r in _list(cat_cb):
            hid = r["hash_id"]
            name = r.get("advert_name")
            loc = r.get("locality", {})
            energy = terrace = parking = condition = None
            area = None
            known = str(hid) in fresh
            try:
                if known:
                    raise _Skip
                d = get_json(f"{API}/{hid}").get("result", {})
                energy = _energy(d)
                terrace = 1 if (d.get("terrace") or d.get("terrace_area")) else 0
                parking = 1 if (d.get("parking") or d.get("parking_lots")
                                or d.get("garage") or d.get("garage_count")) else 0
                condition = _cb_name(d.get("building_condition"))
                area = d.get("usable_area") or d.get("floor_area")
                time.sleep(PACE)
            except (urllib.error.HTTPError, _Skip):
                pass
            yield listing(
                source="sreality", ext_id=str(hid), category=cat,
                name=name, usable_area=None if known else area or area_from_name(name),
                price_czk=int(r.get("price_czk") or 0) or None,
                city=loc.get("city"), citypart=loc.get("citypart"),
                energy=energy, terrace=terrace, parking=parking, condition=condition,
                image=_image(r),
                url=_url(cat_cb, hid, r),
            )
