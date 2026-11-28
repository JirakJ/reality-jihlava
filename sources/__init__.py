"""Source registry. Each module exposes fetch(fresh) -> iterator of listing dicts;
`fresh` is the set of ext_ids already fully refreshed today (see scrape.py)."""
from . import sreality, bezrealitky, idnes, realingo

SOURCES = {
    "sreality": sreality.fetch,
    "bezrealitky": bezrealitky.fetch,
    "idnes": idnes.fetch,
    "realingo": realingo.fetch,
}
