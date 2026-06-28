#!/usr/bin/env python3
"""Scrape sreality.cz for flats/houses for sale in okres Jihlava (district 67).

Stdlib only. Stores every unique listing + full price history in SQLite, so the
price development of each property is tracked across daily runs.

Filtering (energy A/B, ~95 m2, terrace, parking) is NOT done here on purpose:
we store the whole Jihlava market so price trends stay meaningful, then
report.py surfaces the matches. ponytail: one source (sreality, biggest CZ
portal, clean JSON API); add bezrealitky as a second source only if coverage
proves thin.
"""
import json, re, sqlite3, sys, time, urllib.request, urllib.error
from datetime import date, datetime, timezone

DISTRICT_JIHLAVA = 67          # sreality locality_district_id for okres Jihlava
CATEGORIES = {1: "byt", 2: "dum"}   # category_main_cb: 1 flat, 2 house
API = "https://www.sreality.cz/api/v1/estates"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
DB = "data.db"
DETAIL_PACE = 0.35             # seconds between detail fetches, be polite


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def cb_name(v):
    """sreality '*_cb' fields are {'name','value'} dicts (or missing)."""
    return v.get("name") if isinstance(v, dict) else (v or None)


def energy_class(detail):
    name = cb_name(detail.get("energy_efficiency_rating_cb")) or ""
    m = re.search(r"\b([A-G])\b", name)        # "Třída A - mimořádně úsporná" -> A
    return m.group(1) if m else None


def listing_url(category_main, hid, seo):
    kind = "byt" if category_main == 1 else "dum"
    deal = "prodej"
    return f"https://www.sreality.cz/detail/{deal}/{kind}/x/x/{hid}"


def init_db(con):
    con.executescript(
        """
        CREATE TABLE IF NOT EXISTS listings (
            hash_id     INTEGER PRIMARY KEY,
            category    TEXT,           -- byt / dum
            name        TEXT,
            usable_area INTEGER,        -- m2
            price_czk   INTEGER,
            price_m2    INTEGER,
            city        TEXT,
            citypart    TEXT,
            lat         REAL,
            lon         REAL,
            energy      TEXT,           -- A..G
            terrace     INTEGER,        -- 0/1
            parking     INTEGER,        -- 0/1 (parking spot OR garage)
            condition   TEXT,
            image       TEXT,           -- first advert photo URL
            url         TEXT,
            first_seen  TEXT,
            last_seen   TEXT,
            active      INTEGER DEFAULT 1
        );
        CREATE TABLE IF NOT EXISTS price_history (
            hash_id  INTEGER,
            seen_on  TEXT,
            price_czk INTEGER,
            PRIMARY KEY (hash_id, seen_on)
        );
        """
    )
    # migrate older DBs that predate the image column
    if "image" not in {r[1] for r in con.execute("PRAGMA table_info(listings)")}:
        con.execute("ALTER TABLE listings ADD COLUMN image TEXT")


def scrape_list(category_main):
    """Yield (hash_id, advert_name, locality, price_czk, usable_area_guess)."""
    offset, limit = 0, 100   # sreality pages by offset; the `page` param is ignored
    while True:
        url = (f"{API}/search?category_main_cb={category_main}"
               f"&category_type_cb=1&locality_district_id={DISTRICT_JIHLAVA}"
               f"&per_page={limit}&offset={offset}")
        data = get(url)
        results = data.get("results", [])
        for r in results:
            yield r
        total = data.get("pagination", {}).get("total", 0)
        offset += len(results)
        if not results or offset >= total:
            break
        time.sleep(0.2)


def area_from_name(name):
    m = re.search(r"(\d+)\s*m", name or "")
    return int(m.group(1)) if m else None


def main():
    today = date.today().isoformat()
    con = sqlite3.connect(DB)
    init_db(con)
    seen = set()
    new, updated, price_changes = 0, 0, 0

    for cat_cb, cat_name in CATEGORIES.items():
        for r in scrape_list(cat_cb):
            hid = r["hash_id"]
            seen.add(hid)
            price = int(r.get("price_czk") or 0)
            loc = r.get("locality", {})
            name = r.get("advert_name")

            row = con.execute("SELECT price_czk, energy FROM listings WHERE hash_id=?",
                              (hid,)).fetchone()
            # Detail fetch only when we have no enrichment yet (energy unknown).
            energy = terrace = parking = condition = area = lat = lon = None
            if row is None or row[1] is None:
                try:
                    d = get(f"{API}/{hid}").get("result", {})
                    energy = energy_class(d)
                    terrace = 1 if (d.get("terrace") or d.get("terrace_area")) else 0
                    parking = 1 if (d.get("parking") or d.get("parking_lots")
                                    or d.get("garage") or d.get("garage_count")) else 0
                    condition = cb_name(d.get("building_condition"))
                    area = d.get("usable_area") or d.get("floor_area")
                    g = (d.get("locality") or {}).get("gps") or {}
                    lat, lon = g.get("lat"), g.get("lon")
                    time.sleep(DETAIL_PACE)
                except urllib.error.HTTPError:
                    pass
            area = area or area_from_name(name)
            price_m2 = int(price / area) if price and area else None
            imgs = r.get("advert_images") or []
            image = ("https:" + imgs[0]) if imgs and imgs[0].startswith("//") else (imgs[0] if imgs else None)

            if row is None:
                con.execute(
                    """INSERT INTO listings(hash_id,category,name,usable_area,price_czk,
                       price_m2,city,citypart,lat,lon,energy,terrace,parking,condition,
                       image,url,first_seen,last_seen,active)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",
                    (hid, cat_name, name, area, price, price_m2, loc.get("city"),
                     loc.get("citypart"), lat, lon, energy, terrace, parking,
                     condition, image, listing_url(cat_cb, hid, None), today, today))
                new += 1
            else:
                con.execute(
                    "UPDATE listings SET name=?,usable_area=COALESCE(?,usable_area),"
                    "price_czk=?,price_m2=COALESCE(?,price_m2),last_seen=?,active=1,"
                    "energy=COALESCE(?,energy),terrace=COALESCE(?,terrace),"
                    "parking=COALESCE(?,parking),condition=COALESCE(?,condition),"
                    "image=COALESCE(?,image) "
                    "WHERE hash_id=?",
                    (name, area, price, price_m2, today, energy, terrace, parking,
                     condition, image, hid))
                if row[0] != price:
                    price_changes += 1
                updated += 1

            con.execute(
                "INSERT OR REPLACE INTO price_history(hash_id,seen_on,price_czk) VALUES(?,?,?)",
                (hid, today, price))

    # Listings not seen this run = sold/withdrawn. stdlib sqlite3; `%` injects
    # only `?` placeholders, hash_ids bound as params via tuple(seen).
    gone = con.execute("UPDATE listings SET active=0 WHERE active=1 AND hash_id NOT IN (%s)"  # nosemgrep: sqlalchemy-execute-raw-query
                       % ",".join("?" * len(seen)), tuple(seen)).rowcount if seen else 0
    con.commit()
    con.close()
    print(f"[{datetime.now(timezone.utc).isoformat()}] new={new} updated={updated} "
          f"price_changes={price_changes} delisted={gone} total_seen={len(seen)}")


if __name__ == "__main__":
    main()
