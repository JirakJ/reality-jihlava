#!/usr/bin/env python3
"""Surface the listings you care about + their price moves, write MATCHES.md.

Match = your brief: energy A or B, terrace, parking, usable area ~95 m2
(default window 80-115), flat or house for sale, okres Jihlava.
Tune the window with env AREA_MIN / AREA_MAX.
"""
import os, sqlite3
from datetime import date

DB = "data.db"
AREA_MIN = int(os.environ.get("AREA_MIN", 80))
AREA_MAX = int(os.environ.get("AREA_MAX", 115))
ENERGY = ("A", "B")


def fmt(n):
    return f"{n:,}".replace(",", " ") if n else "?"


def price_move(con, hid):
    rows = con.execute(
        "SELECT seen_on, price_czk FROM price_history WHERE uid=? ORDER BY seen_on",
        (hid,)).fetchall()
    if len(rows) < 2 or rows[0][1] == rows[-1][1]:
        return None
    first, last = rows[0][1], rows[-1][1]
    pct = (last - first) / first * 100 if first else 0
    arrow = "↓" if last < first else "↑"
    return f"{arrow} {fmt(first)} → {fmt(last)} Kč ({pct:+.1f}%, {len(rows)} obs)"


def main():
    con = sqlite3.connect(DB)
    q = f"""
        SELECT uid, category, name, usable_area, price_czk, price_m2,
               city, citypart, energy, condition, url, source
        FROM listings
        WHERE active=1
          AND energy IN ({','.join('?'*len(ENERGY))})
          AND terrace=1 AND parking=1
          AND usable_area BETWEEN ? AND ?
        ORDER BY ABS(usable_area-95), price_m2
    """
    # stdlib sqlite3; f-string injects only `?` placeholders, all values bound
    # as params (ENERGY is a constant). Safe variable-length IN clause.
    rows = con.execute(q, (*ENERGY, AREA_MIN, AREA_MAX)).fetchall()  # nosemgrep: sqlalchemy-execute-raw-query

    lines = [f"# Matches — okres Jihlava ({date.today().isoformat()})",
             "",
             f"Energy {'/'.join(ENERGY)} · terrace · parking · "
             f"{AREA_MIN}–{AREA_MAX} m² (ideal 95) · for sale.",
             f"\n**{len(rows)} listing(s).**\n"]
    for (hid, cat, name, area, price, pm2, city, part, energy, cond, url, source) in rows:
        loc = " / ".join(x for x in (city, part) if x)
        lines.append(f"### {name}")
        lines.append(f"- {fmt(price)} Kč · {fmt(pm2)} Kč/m² · {area} m² · "
                     f"třída {energy} · {cat} · {loc} · _{source}_")
        if cond:
            lines.append(f"- stav: {cond}")
        mv = price_move(con, hid)
        if mv:
            lines.append(f"- **cena: {mv}**")
        lines.append(f"- {url}\n")

    open("MATCHES.md", "w").write("\n".join(lines))
    print(f"{len(rows)} matches -> MATCHES.md")
    con.close()


if __name__ == "__main__":
    main()
