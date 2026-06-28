# reality-jihlava

Scrapes [sreality.cz](https://www.sreality.cz) for flats & houses **for sale in
okres Jihlava** (`locality_district_id=67` — Jihlava city + surroundings),
tracks each unique property's **price development** over time, and surfaces the
ones matching a brief: **energy class A/B, terrace, parking, ~95 m²**.

Stdlib Python only — `urllib` + `sqlite3`. No dependencies.

## Run

```bash
python scrape.py     # fetch market -> data.db (+ price_history)
python report.py     # write MATCHES.md from your filters

# visual dashboard (FastAPI, http://127.0.0.1:8000):
python -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python web/app.py
```

Tune the size window: `AREA_MIN=85 AREA_MAX=105 python report.py`.

## How it works

- **scrape.py** pulls the whole Jihlava for-sale market (flats + houses) from
  sreality's JSON API. The *whole* market is stored, not just matches, so price
  trends stay meaningful. Each listing is enriched once via the detail endpoint
  for energy class / terrace / parking / condition. A daily price snapshot goes
  into `price_history`; listings that vanish are marked `active=0` (sold/withdrawn).
- **report.py** queries the matches (energy A/B · terrace · parking · 80–115 m²,
  ranked by closeness to 95 m² then price/m²) and writes `MATCHES.md` with each
  property's price move (`↓ 5 900 000 → 5 600 000 Kč (-5.1%)`).
- **GitHub Action** runs daily and commits `data.db` + `MATCHES.md` back, so the
  price history accumulates without a server.

## Web dashboard (`web/`)

Standalone read-only viewer over `data.db`: photo cards, live filters (type,
energy, area, terrace, parking), and a per-listing **price-development chart**.
Dark UI, vanilla JS + Chart.js, FastAPI backend.

Security: read-only DB handle (`mode=ro`), every query parameterized, all inputs
validated, strict CSP + security headers, same-origin only, bound to
`127.0.0.1`. No auth — it's a localhost personal tool; put a proxy + auth in
front before exposing it.

## Data model (`data.db`)

- `listings` — one row per unique property (`hash_id` PK), current state.
- `price_history` — `(hash_id, seen_on, price_czk)`, append-only.

## Scope / not done

- One source (sreality). Add `bezrealitky.cz` as a second scraper if coverage is thin.
- "Good location" is left to you — the report shows city/citypart; sreality also
  exposes POI distances (school/transport/shop) per listing if you want to rank on them.
