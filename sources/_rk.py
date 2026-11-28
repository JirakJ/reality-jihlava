"""Helpers shared by the real-estate-agency sources (plain HTML scrapes)."""
import html, re, time
from ._util import http

PACE = 0.5      # seconds between requests to one agency site (small servers)

RE_TAGS = re.compile(r"<[^>]+>")
RE_NUM = re.compile(r"\d+(?:[.,]\d+)?")
RE_YES = re.compile(r"ano\b|[1-9]", re.I)
RE_AREA = re.compile(r"(\d+(?:[.,]\d+)?)\s*m(?:²|2\b)")
RE_ENERGY = re.compile(r"([A-G])\b")
RE_OG_IMAGE = re.compile(r'<meta property="og:image" content="(https?://[^"]+)"')
# label -> value markup used by the agencies' detail pages
RE_PAIRS = (
    re.compile(r"<th[^>]*>(.*?)</th>\s*<td[^>]*>(.*?)</td>", re.S),
    re.compile(r'detail-attribute__label">(.*?)</div>\s*'
               r'<div class="detail-attribute__value">(.*?)</div>', re.S),
)
AREA_KEYS = ("užitná plocha", "podlahová plocha", "celková plocha", "plocha")


def text(s):
    t = html.unescape(RE_TAGS.sub(" ", s or "")).replace("\xa0", " ")
    return re.sub(r"\s+", " ", t).strip()


def first(rx, s, group=1):
    m = rx.search(s)
    return m.group(group) if m else None


def number(s):
    """'54,6 m²' -> 54, '1 250 m2' -> 1250, else None."""
    m = RE_NUM.search((s or "").replace(" ", ""))
    return int(float(m.group(0).replace(",", "."))) if m else None


def area_in(name):
    """'byt 2+1 (57,2 m²)' -> 57; None when the title carries no area."""
    m = RE_AREA.search(name or "")
    return int(float(m.group(1).replace(",", "."))) if m else None


def pairs(page):
    """Parameter table of a detail page as {lowercased label: value text}."""
    out = {}
    for rx in RE_PAIRS:
        for k, v in rx.findall(page):
            out.setdefault(text(k).rstrip(":").strip().lower(), text(v))
    return out


def details(page, name=""):
    """Fields only the detail page has. terrace/parking come back as 0/1 (never
    None), which is what lets scrape.py skip the detail call for the rest of the day."""
    p = pairs(page)

    def has(words, in_name):
        return int(any(any(w in k for w in words) and RE_YES.match(v) for k, v in p.items())
                   or bool(re.search(in_name, name or "", re.I)))

    energy = None
    for k, v in p.items():
        if ("energetick" in k or "penb" in k) and RE_ENERGY.match(v):
            if "nedod" not in v.lower():        # 'G - průkaz nedodán' is a placeholder
                energy = v[0]
            break
    return {
        "usable_area": next((number(p[k]) for k in AREA_KEYS if number(p.get(k))), None),
        "energy": energy,
        "terrace": has(("teras",), r"teras"),
        "parking": has(("parkov", "garáž"), r"garáž|parkov"),
        "image": first(RE_OG_IMAGE, page),
    }


def enrich(row, fresh):
    """Fill a list-page row from its detail page, once a day. A detail that fails
    to load leaves the row un-enriched (retried on the next run) instead of
    failing the whole source."""
    if row["ext_id"] in fresh:
        return row
    time.sleep(PACE)
    try:
        extra = details(http(row["url"]), row["name"])
    except Exception:
        return row
    for k, v in extra.items():
        if v is not None and (k != "usable_area" or not row.get(k)):
            row[k] = v
    return row
