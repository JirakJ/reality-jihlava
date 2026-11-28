"""Source registry. Each module exposes fetch(fresh) -> iterator of listing dicts;
`fresh` is the set of ext_ids already fully refreshed today (see scrape.py)."""
from . import sreality, bezrealitky, idnes, realingo, remax, citygroup, nonstop, homolka

SOURCES = {
    # portals
    "sreality": sreality.fetch,
    "bezrealitky": bezrealitky.fetch,
    "idnes": idnes.fetch,
    "realingo": realingo.fetch,
    # real-estate agencies' own sites (Vysočina)
    "remax": remax.fetch,
    "citygroup": citygroup.fetch,
    "nonstop": nonstop.fetch,
    "homolka": homolka.fetch,
}
