"""Shared helpers for source modules. Stdlib only."""
import json, re, time, urllib.request, urllib.error
from http.client import HTTPException

UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"


def http(url, *, data=None, headers=None, timeout=30, retries=3, backoff=1.5):
    # Accept-Language + Connection:close make picky CDNs (idnes) stop resetting.
    h = {"User-Agent": UA, "Accept": "text/html,application/xhtml+xml,application/json",
         "Accept-Language": "cs,en;q=0.8", "Connection": "close"}
    if headers:
        h.update(headers)
    body = data.encode() if isinstance(data, str) else data
    req = urllib.request.Request(url, data=body, headers=h)
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code < 500 or attempt == retries - 1:    # 4xx will not get better
                raise
            time.sleep(backoff * (attempt + 1))
        except (OSError, HTTPException):    # resets, timeouts, truncated bodies
            if attempt == retries - 1:
                raise
            time.sleep(backoff * (attempt + 1))   # idnes resets intermittently; back off


def get_json(url, **kw):
    return json.loads(http(url, **kw))


def post_json(url, payload, headers=None, **kw):
    h = {"Content-Type": "application/json"}
    if headers:
        h.update(headers)
    return json.loads(http(url, data=json.dumps(payload), headers=h, **kw))


def area_from_name(name):
    m = re.search(r"(\d+)\s*m", name or "")
    return int(m.group(1)) if m else None


def to_int_price(s):
    """'4 600 000 Kč' / '4\xa0600\xa0000' -> 4600000, else None."""
    digits = re.sub(r"[^\d]", "", (s or "").replace("\xa0", ""))
    return int(digits) if digits else None


# A listing dict has these keys; missing optional fields default to None.
FIELDS = ("source", "ext_id", "category", "name", "usable_area", "price_czk",
          "city", "citypart", "energy", "terrace", "parking", "condition",
          "image", "url")


def listing(**kw):
    d = {k: None for k in FIELDS}
    d.update(kw)
    return d
