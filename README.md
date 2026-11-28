# reality-jihlava

**Live dashboard: <https://jirakj.github.io/reality-jihlava/>** — refreshed every 6 hours.

Scrapes Czech real-estate portals and local agencies' sites for flats & houses **for sale in/around okres
Jihlava**, tracks each unique property's **price development** over time, and
surfaces the ones matching a brief: **energy class A/B, terrace, parking, ~95 m²**.

Everything is stdlib Python only — `urllib` + `sqlite3`, no dependencies. The
dashboard is a static page (vanilla JS) published on GitHub Pages.

## Sources (`sources/`)

Each source is a module exposing `fetch()` → common listing dicts; `scrape.py`
orchestrates them and keys everything by `uid = "source:ext_id"`.

| Source | How | Data | Images |
| --- | --- | --- | --- |
| **sreality** | JSON API, district 67 | full (energy/terrace/parking via detail) | ✓ via whitelisted `fl` preset |
| **bezrealitky** | GraphQL, `regionOsmIds R441185` | full | ✓ open CDN |
| **idnes** | HTML scrape, `okres-jihlava` | price/area/locality only | ✓ open CDN |
| **realingo** | `__NEXT_DATA__` JSON, ~15 km radius | price/area/locality only | ✓ open CDN |

Real-estate agencies' own sites (Vysočina) — offers often appear here before they
reach the portals, and give one more price point for cross-portal matching:

| Source | How | Data |
| --- | --- | --- |
| **remax** (RE/MAX) | HTML list, `…/vysocina/jihlava/` | price/area/energy from the list |
| **citygroup** | HTML list (site's okres filter) + detail | full (area/energy/terrace/parking via detail) |
| **nonstop** (1. Nonstop Reality) | HTML cards + detail | full via detail |
| **homolka** (Reality Homolka) | HTML list + detail | full via detail |

Agency sites that cover more than the okres are filtered against the list of its
123 obce (`sources/_okres.py`). Detail pages are fetched once a day per listing
(`sources/_rk.py`), with a pause between requests — these are small servers.

Notes:
- **sreality images**: the sdn CDN rejects raw URLs (401) and arbitrary resize
  params (400) — it only serves a whitelisted set of `fl` transform presets.
  `?fl=res,800,600,3|shr,,20|webp,60` (gravity 3 + sharpen) returns a real,
  hotlinkable photo; found by intercepting what the homepage browser requests.
- **energy/terrace/parking** only come from sreality + bezrealitky on the list
  level. idnes/realingo expose them on detail pages only — not fetched (keeps the
  crawl fast/cron-friendly), so those listings won't appear in the strict A/B +
  terrace + parking filter. They still feed coverage, images, and price history.
- **Cross-portal matching** ("⇄ Shody portálů" in the UI): the
  same property listed on several portals is grouped and shown with a
  price-per-portal table. Heuristic key = category + obec + area + disposition,
  then split into ±15 % price clusters (the same flat sits within ~15 % across
  portals; bigger jumps = distinct units). Address-only names (realingo) attach
  to the nearest-price group. The per-portal price spread surfaces mis-grouping.
- Add a source: drop a `sources/<name>.py` with `fetch()` and register it in
  `sources/__init__.py`.

## Run

```bash
python3 scrape.py     # fetch market -> data.db (+ price_history)
python3 report.py     # write MATCHES.md from your filters

# visual dashboard (http://127.0.0.1:8000):
python3 build_site.py && python3 -m http.server -d _site
```

Tune the size window: `AREA_MIN=85 AREA_MAX=105 python report.py`.

## How it works

- **scrape.py** pulls the whole Jihlava for-sale market (flats + houses) from
  every source. The *whole* market is stored, not just matches, so price
  trends stay meaningful. sreality listings are enriched once via the detail endpoint
  for energy class / terrace / parking / condition. A daily price snapshot goes
  into `price_history`; listings that vanish are marked `active=0` (sold/withdrawn).
  Runs several times a day: prices refresh on every run, the per-listing detail
  calls happen once a day. A source that fails mid-crawl (idnes resets
  connections under load) keeps its listings active and raises a warning on the
  run — only a complete crawl may mark unseen listings as gone.
- **report.py** queries the matches (energy A/B · terrace · parking · 80–115 m²,
  ranked by closeness to 95 m² then price/m²) and writes `MATCHES.md` with each
  property's price move (`↓ 5 900 000 → 5 600 000 Kč (-5.1%)`).
- **build_site.py** exports the active listings and their price history into
  `_site/data.json` next to the static page from `web/static/`.
- **GitHub Action** (`.github/workflows/scrape.yml`) runs every 6 hours: scrapes,
  commits `data.db` + `MATCHES.md` back, and deploys `_site/` to GitHub Pages, so
  the price history accumulates without a server. A push that touches the
  dashboard code redeploys without scraping.

## Web dashboard (`web/static/`)

Read-only static viewer: photo cards, live filters (type, energy, area, terrace,
parking), cross-portal grouping, and a per-listing **price-development chart**.
Dark UI, vanilla JS + Chart.js. All filtering, sorting and grouping runs in the
browser (`logic.js`) over one `data.json` snapshot.

Security: no backend. Scraped strings are escaped before they reach the DOM,
links and images are limited to `http(s)`, a strict CSP (meta tag) pins script
and image hosts, and Chart.js is loaded with a subresource-integrity hash. The
page is `noindex`.

## Data model (`data.db`)

- `listings` — one row per portal listing (`uid = "source:ext_id"` PK), current state.
- `price_history` — `(uid, seen_on, price_czk)`, one price per listing per day.

## Scope / not done

- "Good location" is left to you — the report shows city/citypart; sreality also
  exposes POI distances (school/transport/shop) per listing if you want to rank on them.
