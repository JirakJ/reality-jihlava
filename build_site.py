#!/usr/bin/env python3
"""Build the static dashboard (GitHub Pages) from data.db into _site/.

Copies web/static/ and writes data.json: every active listing plus its price
history, which the page filters, sorts and groups in the browser (logic.js).
Stdlib only.  Preview:  python3 build_site.py && python3 -m http.server -d _site
"""
import json
import shutil
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data.db"
STATIC = ROOT / "web" / "static"
OUT = ROOT / "_site"

COLS = ("uid", "source", "category", "name", "usable_area", "price_czk", "price_m2",
        "city", "citypart", "energy", "terrace", "parking", "condition", "image",
        "url", "first_seen")
LISTINGS_SQL = (
    "SELECT uid, source, category, name, usable_area, price_czk, price_m2, city, "
    "citypart, energy, terrace, parking, condition, image, url, first_seen "
    "FROM listings WHERE active = 1 ORDER BY rowid")   # column order = COLS


def change_points(points):
    """[(date, price), …] sorted by date -> only the days the price changed, plus
    the last observation so the chart still ends on the last day seen."""
    out = []
    for day, price in points:
        if not out or out[-1][1] != price:
            out.append([day, price])
    if out and out[-1][0] != points[-1][0]:
        out.append(list(points[-1]))
    return out


def export(con):
    history = {}
    for uid, day, price in con.execute(
            "SELECT h.uid, h.seen_on, h.price_czk FROM price_history h "
            "JOIN listings l ON l.uid = h.uid WHERE l.active = 1 "
            "ORDER BY h.uid, h.seen_on"):
        history.setdefault(uid, []).append((day, price))
    listings = []
    for row in con.execute(LISTINGS_SQL):
        item = dict(zip(COLS, row))
        item["h"] = change_points(history.get(item["uid"], []))
        listings.append(item)
    return listings


def main():
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)   # read-only handle
    try:
        listings = export(con)
    finally:
        con.close()
    if OUT.exists():
        shutil.rmtree(OUT)
    shutil.copytree(STATIC, OUT)
    data = {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "listings": listings}
    (OUT / "data.json").write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(listings)} listings -> {OUT / 'data.json'}")


if __name__ == "__main__":
    main()
