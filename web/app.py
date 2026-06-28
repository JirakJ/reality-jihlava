#!/usr/bin/env python3
"""Standalone web dashboard over the scraped Jihlava real-estate data.

Read-only viewer: cards with photos + filters + per-listing price-development
chart. Security boundaries that matter for a local data app are enforced:
read-only DB handle, every query parameterized, all inputs validated, strict
CSP/security headers, same-origin only, bound to 127.0.0.1.

ponytail: no auth — localhost-only personal tool over public listings. Add a
reverse proxy + auth before ever exposing it.  Run:  python web/app.py
"""
import re
import sqlite3
import unicodedata
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Query, HTTPException
from fastapi import Path as PathParam
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

ROOT = Path(__file__).resolve().parent
DB = ROOT.parent / "data.db"

# Whitelisted sort keys -> fixed ORDER BY (user input never reaches SQL text).
SORTS = {
    "best":     "ABS(usable_area-95) ASC, price_m2 ASC",
    "price":    "price_czk ASC",
    "price_d":  "price_czk DESC",
    "area":     "usable_area DESC",
    "pm2":      "price_m2 ASC",
    "newest":   "first_seen DESC",
}

CSP = ("default-src 'self'; "
       "script-src 'self' https://cdn.jsdelivr.net; "
       "style-src 'self'; "
       # image CDNs of the sources (sreality sdn needs the whitelisted fl preset)
       "img-src 'self' data: https://*.sdn.cz https://api.bezrealitky.cz https://*.1gr.cz https://www.realingo.cz; "
       "connect-src 'self'; object-src 'none'; base-uri 'none'; "
       "frame-ancestors 'none'; form-action 'self'")


class SecurityHeaders(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        resp = await call_next(request)
        resp.headers["Content-Security-Policy"] = CSP
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["Permissions-Policy"] = "geolocation=(), camera=(), microphone=()"
        resp.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        return resp


app = FastAPI(title="Reality Jihlava", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(SecurityHeaders)


def db():
    if not DB.exists():
        raise HTTPException(503, "data.db missing — run scrape.py first")
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)   # read-only handle
    con.row_factory = sqlite3.Row
    return con


@app.get("/api/listings")
def listings(
    category: Optional[str] = Query(None, pattern="^(byt|dum)$"),
    energy: Optional[str] = Query(None, pattern="^[A-G](,[A-G])*$"),
    area_min: int = Query(0, ge=0, le=10000),
    area_max: int = Query(10000, ge=0, le=10000),
    terrace: Optional[int] = Query(None, ge=0, le=1),
    parking: Optional[int] = Query(None, ge=0, le=1),
    source: Optional[str] = Query(None, pattern="^[a-z]+(,[a-z]+)*$"),
    has_price: int = Query(0, ge=0, le=1),
    sort: str = Query("best"),
    limit: int = Query(400, ge=1, le=1000),
):
    if sort not in SORTS:
        raise HTTPException(422, "bad sort")
    where = ["active=1", "usable_area BETWEEN ? AND ?"]
    args = [area_min, area_max]
    if category:
        where.append("category=?"); args.append(category)
    if source:
        s = source.split(",")
        where.append(f"source IN ({','.join('?'*len(s))})"); args += s
    if energy:
        codes = energy.split(",")
        where.append(f"energy IN ({','.join('?'*len(codes))})"); args += codes
    if terrace is not None:
        where.append("terrace=?"); args.append(terrace)
    if parking is not None:
        where.append("parking=?"); args.append(parking)
    if has_price:
        where.append("price_czk>0")
    sql = (f"SELECT uid,source,category,name,usable_area,price_czk,price_m2,city,"
           f"citypart,energy,terrace,parking,condition,image,url "
           f"FROM listings WHERE {' AND '.join(where)} "
           f"ORDER BY {SORTS[sort]} LIMIT 3000")
    with db() as con:
        rows = [dict(r) for r in con.execute(sql, args)]

    # Collapse cross-portal duplicates: one card per property, keeping the
    # sort-order representative (first in the SQL-sorted set). The card carries
    # every portal's offer so the price comparison stays visible.
    gid = {}
    for i, cl in enumerate(_cluster_groups(rows)):
        for it in cl:
            gid[it["uid"]] = i
    reps, order = {}, []
    for r in rows:
        g = gid[r["uid"]]
        if g not in reps:
            rep = dict(r)
            rep["members"] = []
            reps[g] = rep
            order.append(g)
        reps[g]["members"].append(r)

    out = []
    for g in order[:limit]:
        rep = reps[g]
        mem = rep.pop("members")
        srcs = sorted({m["source"] for m in mem})
        rep["portals"] = srcs
        rep["n_portals"] = len(srcs)
        rep["offers"] = sorted(
            ({"source": m["source"], "price_czk": m["price_czk"],
              "price_m2": m["price_m2"], "url": m["url"]} for m in mem),
            key=lambda x: x["price_czk"] or 1 << 62)
        out.append(rep)
    return out


@app.get("/api/listings/{uid}/history")
def history(uid: str = PathParam(max_length=64, pattern="^[a-z]+:[A-Za-z0-9]+$")):
    with db() as con:
        rows = con.execute(
            "SELECT seen_on,price_czk FROM price_history WHERE uid=? "
            "ORDER BY seen_on", (uid,)).fetchall()
        cur = con.execute("SELECT name,url FROM listings WHERE uid=?",
                          (uid,)).fetchone()
    if not cur:
        raise HTTPException(404, "unknown listing")
    return {"name": cur["name"], "url": cur["url"],
            "points": [{"date": r["seen_on"], "price": r["price_czk"]} for r in rows]}


@app.get("/api/stats")
def stats():
    with db() as con:
        r = con.execute(
            "SELECT COUNT(*) total, "
            "SUM(category='byt') byty, SUM(category='dum') domy, "
            "SUM(energy IN ('A','B')) ab "
            "FROM listings WHERE active=1").fetchone()
        by_src = con.execute(
            "SELECT source, COUNT(*) n FROM listings WHERE active=1 "
            "GROUP BY source ORDER BY n DESC").fetchall()
    out = dict(r)
    out["sources"] = {row["source"]: row["n"] for row in by_src}
    return out


DISP_RE = re.compile(r"(\d\s*\+\s*(?:kk|\d))", re.I)


def _norm(s):
    """lowercase + strip diacritics, for matching obec names across portals."""
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower().strip()


def _disp(name):
    """'Prodej bytu 3+kk 74 m²' -> '3+kk'; '' when the name has no disposition."""
    m = DISP_RE.search(name or "")
    return m.group(1).replace(" ", "").lower() if m else ""


def _avg(items):
    p = [i["price_czk"] for i in items if i["price_czk"]]
    return sum(p) / len(p) if p else None


def _cluster_groups(rows):
    """Partition listings so cross-portal duplicates of one property land in the
    same group. Key = category + obec + area + disposition; disposition-less
    names (realingo addresses) attach to the nearest-price same-area bucket; each
    bucket is split into ±15% price clusters (same flat sits within ~15% across
    portals, bigger jumps = distinct units). Every row lands in exactly one
    cluster (non-bucketable / priceless rows become singletons)."""
    base = lambda r: (r["category"], _norm(r["city"]), r["usable_area"])
    buckets, loose, singles = {}, [], []
    for r in rows:
        if r["usable_area"] is None or not r["city"]:
            singles.append([r]); continue
        d = _disp(r["name"])
        if d:
            buckets.setdefault(base(r) + (d,), []).append(r)
        else:
            loose.append(r)
    by_base = {}
    for key in buckets:
        by_base.setdefault(key[:3], []).append(key)
    for r in loose:
        cands = by_base.get(base(r))
        if cands and r["price_czk"]:
            key = min(cands, key=lambda k: abs((_avg(buckets[k]) or 0) - r["price_czk"]))
            buckets[key].append(r)
        else:
            # no disposition bucket at this base (e.g. houses — they never have a
            # X+kk) → group dispositionless items together; price clustering splits
            # distinct units. Bucketing then handles singletons naturally.
            buckets.setdefault(base(r) + ("",), []).append(r)
    clusters = []
    for items in buckets.values():
        priced = sorted((i for i in items if i["price_czk"]), key=lambda i: i["price_czk"])
        cur = []
        for it in priced:
            if cur and it["price_czk"] > cur[-1]["price_czk"] * 1.15:
                clusters.append(cur); cur = []
            cur.append(it)
        if cur:
            clusters.append(cur)
        clusters += [[i] for i in items if not i["price_czk"]]   # priceless -> own card
    return clusters + singles


@app.get("/api/matches")
def matches():
    """Same property listed on multiple portals, with a per-portal price table.
    Grouping via _cluster_groups; only cross-portal (>=2 source) clusters shown."""
    with db() as con:
        rows = [dict(r) for r in con.execute(
            "SELECT uid,source,category,name,usable_area,price_czk,price_m2,city,"
            "citypart,energy,image,url FROM listings WHERE active=1 "
            "AND usable_area IS NOT NULL AND city IS NOT NULL")]
    out = []
    for cl in _cluster_groups(rows):
        if len({i["source"] for i in cl}) < 2:
            continue
        cl = sorted(cl, key=lambda i: i["price_czk"] or 1 << 62)
        prices = [i["price_czk"] for i in cl if i["price_czk"]]
        out.append({
            "category": cl[0]["category"], "area": cl[0]["usable_area"],
            "city": cl[0]["city"], "citypart": cl[0]["citypart"],
            "energy": next((i["energy"] for i in cl if i["energy"]), None),
            "image": next((i["image"] for i in cl if i["image"]), None),
            "sources": sorted({i["source"] for i in cl}),
            "spread": (max(prices) - min(prices)) if len(prices) > 1 else 0,
            "min_price": min(prices) if prices else None,
            "listings": cl,
        })
    out.sort(key=lambda g: (-len(g["sources"]), -(g["spread"] or 0)))
    return out


app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")


@app.get("/")
def index():
    return FileResponse(ROOT / "static" / "index.html")


if __name__ == "__main__":
    import uvicorn
    # 127.0.0.1 only — never bind 0.0.0.0 without auth + TLS in front.
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="info", server_header=False)
