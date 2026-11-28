#!/usr/bin/env python3
"""Multi-source scraper for flats/houses for sale in/around okres Jihlava.

Sources (see sources/): the portals sreality, bezrealitky, idnes, realingo and
the agencies' own sites remax, citygroup, nonstop, homolka. Each yields a
common listing dict; this orchestrator upserts into SQLite keyed by
uid = "source:ext_id", records a daily price snapshot per listing, and marks a
source's unseen listings inactive (sold/withdrawn).

Runs several times a day: prices are refreshed on every run, while per-listing
detail calls (sreality, agency sites) happen once a day. A source that fails mid-crawl keeps
its listings active — only a complete crawl may mark the unseen ones as gone.
"""
import sqlite3
from datetime import date, datetime, timezone

from sources import SOURCES
from sources._util import FIELDS

DB = "data.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings(
  uid TEXT PRIMARY KEY, source TEXT, ext_id TEXT, category TEXT, name TEXT,
  usable_area INTEGER, price_czk INTEGER, price_m2 INTEGER, city TEXT, citypart TEXT,
  energy TEXT, terrace INTEGER, parking INTEGER, condition TEXT, image TEXT, url TEXT,
  first_seen TEXT, last_seen TEXT, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS price_history(
  uid TEXT, seen_on TEXT, price_czk INTEGER, PRIMARY KEY(uid, seen_on));
"""


def migrate(con):
    """Upgrade the old single-source (hash_id PK) schema to multi-source."""
    cols = {r[1] for r in con.execute("PRAGMA table_info(listings)")}
    if not cols or "uid" in cols:
        return
    con.executescript(
        "ALTER TABLE listings RENAME TO listings_old;"
        "ALTER TABLE price_history RENAME TO price_history_old;")
    con.executescript(SCHEMA)
    con.execute(
        "INSERT INTO listings(uid,source,ext_id,category,name,usable_area,price_czk,"
        "price_m2,city,citypart,energy,terrace,parking,condition,image,url,"
        "first_seen,last_seen,active) "
        "SELECT 'sreality:'||hash_id,'sreality',CAST(hash_id AS TEXT),category,name,"
        "usable_area,price_czk,price_m2,city,citypart,energy,terrace,parking,condition,"
        "NULL,url,first_seen,last_seen,active FROM listings_old")
    con.execute(
        "INSERT OR IGNORE INTO price_history(uid,seen_on,price_czk) "
        "SELECT 'sreality:'||hash_id,seen_on,price_czk FROM price_history_old")
    con.executescript("DROP TABLE listings_old; DROP TABLE price_history_old;")


INSERT = (
    "INSERT INTO listings(uid,source,ext_id,category,name,usable_area,price_czk,"
    "price_m2,city,citypart,energy,terrace,parking,condition,image,url,"
    "first_seen,last_seen,active) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)")

UPDATE = (
    "UPDATE listings SET name=?,usable_area=COALESCE(?,usable_area),price_czk=?,"
    "price_m2=COALESCE(?,price_m2),last_seen=?,active=1,city=COALESCE(?,city),"
    "citypart=COALESCE(?,citypart),energy=COALESCE(?,energy),"
    "terrace=COALESCE(?,terrace),parking=COALESCE(?,parking),"
    "condition=COALESCE(?,condition),image=COALESCE(?,image) WHERE uid=?")


def main():
    today = date.today().isoformat()
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)
    migrate(con)
    report = []

    for name, fetch in SOURCES.items():
        seen, new, upd, changes = set(), 0, 0, 0
        err = None
        # enriched earlier today -> the source may skip its per-listing detail call
        fresh = {r[0] for r in con.execute(
            "SELECT ext_id FROM listings WHERE source=? AND last_seen=? "
            "AND terrace IS NOT NULL", (name, today))}
        try:
            for l in fetch(fresh):
                uid = f"{l['source']}:{l['ext_id']}"
                if uid in seen:
                    continue
                seen.add(uid)
                price = l["price_czk"]
                row = con.execute("SELECT price_czk, usable_area FROM listings WHERE uid=?",
                                  (uid,)).fetchone()
                area = l["usable_area"] or (row[1] if row else None)
                pm2 = int(price / area) if price and area else None
                if row is None:
                    con.execute(INSERT, (
                        uid, l["source"], l["ext_id"], l["category"], l["name"], area,
                        price, pm2, l["city"], l["citypart"], l["energy"], l["terrace"],
                        l["parking"], l["condition"], l["image"], l["url"], today, today))
                    new += 1
                else:
                    con.execute(UPDATE, (
                        l["name"], area, price, pm2, today, l["city"], l["citypart"],
                        l["energy"], l["terrace"], l["parking"], l["condition"],
                        l["image"], uid))
                    if row[0] != price and price:
                        changes += 1
                    upd += 1
                if price:
                    con.execute("INSERT OR REPLACE INTO price_history(uid,seen_on,price_czk) "
                                "VALUES(?,?,?)", (uid, today, price))
        except Exception as e:                       # one source failing must not kill the rest
            err = repr(e)
        if seen and not err:
            # complete crawl -> mark this source's unseen listings as gone
            con.execute(  # nosemgrep: sqlalchemy-execute-raw-query — only `?` placeholders, values bound
                f"UPDATE listings SET active=0 WHERE source=? AND active=1 AND "
                f"uid NOT IN ({','.join('?'*len(seen))})", (name, *seen))
        con.commit()
        report.append((name, new, upd, changes, len(seen), err))

    con.close()
    stamp = datetime.now(timezone.utc).isoformat()
    print(f"[{stamp}]")
    for name, new, upd, ch, s, err in report:
        line = f"  {name:12} new={new:4} upd={upd:4} dprice={ch:3} seen={s:4}"
        print(line + (f"  ERROR={err}" if err else ""))
        if err:     # shows up as an annotation on the GitHub Actions run
            print(f"::warning title=scrape {name}::incomplete crawl, listings kept active: {err}")


if __name__ == "__main__":
    main()
