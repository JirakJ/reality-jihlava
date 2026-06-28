"""Source registry. Each module exposes fetch() -> iterator of listing dicts."""
from . import sreality, bezrealitky, idnes, realingo

SOURCES = {
    "sreality": sreality.fetch,
    "bezrealitky": bezrealitky.fetch,
    "idnes": idnes.fetch,
    "realingo": realingo.fetch,
}
